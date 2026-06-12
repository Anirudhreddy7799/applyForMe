"""
ApplyForMe — Web Dashboard
Run with: python dashboard.py
"""
import csv
import io
import json
import os
import signal
import sqlite3
import subprocess
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path

import yaml
from flask import (
    Flask, Response, jsonify, redirect, render_template,
    request, stream_with_context, url_for
)

BASE_DIR = Path(__file__).parent.parent.parent
CONFIG_PATH = BASE_DIR / "config" / "config.yaml"
DB_PATH = BASE_DIR / "data" / "applications.db"

_bot_proc = None
_bot_lock = threading.Lock()
_log_lines = []
_log_lock = threading.Lock()


def create_app():
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.secret_key = "applyforme-ui-2026"

    def _db():
        if not DB_PATH.exists():
            return None
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        return conn

    def _load_cfg():
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH) as f:
                return yaml.safe_load(f) or {}
        return {}

    def _save_cfg(data: dict):
        with open(CONFIG_PATH, "w") as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

    def _db_stats():
        conn = _db()
        if not conn:
            return {}
        try:
            rows = conn.execute(
                "SELECT status, COUNT(*) as cnt FROM applications GROUP BY status"
            ).fetchall()
            return {r["status"]: r["cnt"] for r in rows}
        finally:
            conn.close()

    def _portal_stats():
        conn = _db()
        if not conn:
            return []
        try:
            rows = conn.execute("""
                SELECT portal,
                       SUM(CASE WHEN status='applied' THEN 1 ELSE 0 END) as applied,
                       SUM(CASE WHEN status='failed'  THEN 1 ELSE 0 END) as failed
                FROM applications GROUP BY portal ORDER BY applied DESC
            """).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def _profile_stats():
        conn = _db()
        if not conn:
            return []
        try:
            rows = conn.execute("""
                SELECT profile, COUNT(*) as total
                FROM applications WHERE status='applied'
                GROUP BY profile ORDER BY total DESC
            """).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def _daily_stats(days=30):
        conn = _db()
        if not conn:
            return []
        try:
            rows = conn.execute("""
                SELECT substr(applied_at,1,10) as day, COUNT(*) as cnt
                FROM applications WHERE status='applied'
                  AND applied_at >= date('now',?)
                GROUP BY day ORDER BY day
            """, (f"-{days} days",)).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    @app.route("/")
    def dashboard():
        stats = _db_stats()
        applied  = stats.get("applied", 0)
        failed   = stats.get("failed", 0)
        skipped  = stats.get("skipped", 0)
        total    = applied + failed
        rate     = round(applied / total * 100) if total > 0 else 0
        portal_data  = _portal_stats()
        profile_data = _profile_stats()
        daily_data   = _daily_stats(30)
        conn = _db()
        recent = []
        if conn:
            try:
                rows = conn.execute("""
                    SELECT job_title, company, portal, profile, pay_rate, status, applied_at, job_url
                    FROM applications ORDER BY applied_at DESC LIMIT 15
                """).fetchall()
                recent = [dict(r) for r in rows]
            finally:
                conn.close()
        return render_template("dashboard.html",
            applied=applied, failed=failed, skipped=skipped, rate=rate,
            portal_data=portal_data, profile_data=profile_data,
            daily_data=daily_data, recent=recent)

    @app.route("/jobs")
    def jobs():
        page     = int(request.args.get("page", 1))
        per_page = 25
        portal   = request.args.get("portal", "")
        profile  = request.args.get("profile", "")
        status   = request.args.get("status", "")
        search   = request.args.get("q", "")
        conn = _db()
        rows, total, portals_list, profiles_list = [], 0, [], []
        if conn:
            try:
                where, params = [], []
                if portal:
                    where.append("portal=?"); params.append(portal)
                if profile:
                    where.append("profile=?"); params.append(profile)
                if status:
                    where.append("status=?"); params.append(status)
                if search:
                    where.append("(job_title LIKE ? OR company LIKE ?)")
                    params += [f"%{search}%", f"%{search}%"]
                clause = ("WHERE " + " AND ".join(where)) if where else ""
                total = conn.execute(
                    f"SELECT COUNT(*) FROM applications {clause}", params
                ).fetchone()[0]
                offset = (page - 1) * per_page
                db_rows = conn.execute(f"""
                    SELECT id, job_title, company, portal, profile, pay_rate,
                           status, applied_at, job_url, notes
                    FROM applications {clause}
                    ORDER BY applied_at DESC
                    LIMIT ? OFFSET ?
                """, params + [per_page, offset]).fetchall()
                rows = [dict(r) for r in db_rows]
                portals_list  = [r[0] for r in conn.execute("SELECT DISTINCT portal FROM applications").fetchall()]
                profiles_list = [r[0] for r in conn.execute("SELECT DISTINCT profile FROM applications").fetchall()]
            finally:
                conn.close()
        pages = (total + per_page - 1) // per_page
        return render_template("jobs.html",
            jobs=rows, total=total, page=page, pages=pages,
            portal=portal, profile=profile, status=status, search=search,
            portals_list=portals_list, profiles_list=profiles_list)

    @app.route("/config", methods=["GET", "POST"])
    def config():
        cfg = _load_cfg()
        saved = False
        error = None
        if request.method == "POST":
            try:
                f = request.form
                cfg.setdefault("personal", {})
                cfg["personal"]["first_name"]  = f.get("first_name", "")
                cfg["personal"]["last_name"]   = f.get("last_name", "")
                cfg["personal"]["email"]       = f.get("email", "")
                cfg["personal"]["phone"]       = f.get("phone", "")
                cfg["personal"]["linkedin_url"]= f.get("linkedin_url", "")
                cfg["personal"]["github_url"]  = f.get("github_url", "")
                cfg["personal"].setdefault("location", {})
                cfg["personal"]["location"]["city"]    = f.get("city", "")
                cfg["personal"]["location"]["state"]   = f.get("state", "")
                cfg["personal"]["location"]["zip"]     = f.get("zip", "")
                cfg["personal"]["location"]["country"] = f.get("country", "USA")
                cfg["personal"]["authorized_to_work"]  = f.get("authorized_to_work") == "on"
                cfg["personal"]["require_sponsorship"] = f.get("require_sponsorship") == "on"
                claude_key = f.get("claude_api_key", "").strip()
                if claude_key:
                    cfg["claude_api_key"] = claude_key
                cfg["cover_letter_template"] = f.get("cover_letter_template", "")
                cfg.setdefault("answers", {})
                cfg["answers"]["years_experience"]   = f.get("years_experience", "")
                cfg["answers"]["highest_education"]  = f.get("highest_education", "")
                cfg["answers"]["field_of_study"]     = f.get("field_of_study", "")
                cfg["answers"]["desired_hourly_rate"]= f.get("desired_hourly_rate", "85")
                cfg["answers"]["current_employer"]   = f.get("current_employer", "")
                cfg["answers"]["start_availability"] = f.get("start_availability", "")
                cfg.setdefault("criteria", {})
                cfg["criteria"]["min_hourly_rate"] = int(f.get("min_hourly_rate", 65))
                cfg["criteria"]["max_hourly_rate"] = int(f.get("max_hourly_rate", 200))
                excl_raw = f.get("excluded_keywords", "")
                cfg["criteria"]["excluded_keywords"] = [k.strip() for k in excl_raw.split("\n") if k.strip()]
                cfg.setdefault("profiles", {})
                for pname in ["frontend", "backend", "fullstack"]:
                    cfg["profiles"].setdefault(pname, {})
                    cfg["profiles"][pname]["enabled"]     = f.get(f"{pname}_enabled") == "on"
                    cfg["profiles"][pname]["resume_path"] = f.get(f"{pname}_resume", "")
                    sq_raw = f.get(f"{pname}_queries", "")
                    cfg["profiles"][pname]["search_queries"] = [q.strip() for q in sq_raw.split("\n") if q.strip()]
                cfg.setdefault("portals", {})
                for portal_name in ["dice", "indeed", "ziprecruiter", "techfetch", "monster", "careerbuilder", "glassdoor"]:
                    cfg["portals"].setdefault(portal_name, {})
                    cfg["portals"][portal_name]["enabled"]  = f.get(f"{portal_name}_enabled") == "on"
                    cfg["portals"][portal_name]["username"] = f.get(f"{portal_name}_username", "")
                    pw = f.get(f"{portal_name}_password", "")
                    if pw:
                        cfg["portals"][portal_name]["password"] = pw
                cfg.setdefault("email", {})
                cfg["email"]["gmail_address"]      = f.get("gmail_address", "")
                gapp = f.get("gmail_app_password", "")
                if gapp:
                    cfg["email"]["gmail_app_password"] = gapp
                cfg.setdefault("settings", {})
                cfg["settings"]["headless"]            = f.get("headless") == "on"
                cfg["settings"]["dry_run"]             = f.get("dry_run") == "on"
                cfg["settings"]["max_jobs_per_run"]    = int(f.get("max_jobs_per_run", 100))
                cfg["settings"]["max_jobs_per_portal"] = int(f.get("max_jobs_per_portal", 30))
                cfg["settings"]["delay_min_seconds"]   = int(f.get("delay_min_seconds", 3))
                cfg["settings"]["delay_max_seconds"]   = int(f.get("delay_max_seconds", 8))
                cfg["settings"]["skip_already_applied"]= f.get("skip_already_applied") == "on"
                cfg["settings"]["log_level"]           = f.get("log_level", "INFO")
                _save_cfg(cfg)
                saved = True
            except Exception as e:
                error = str(e)
        return render_template("config.html", cfg=cfg, saved=saved, error=error)

    @app.route("/run")
    def run_page():
        cfg = _load_cfg()
        portals  = [p for p, v in cfg.get("portals", {}).items() if v.get("enabled", False)]
        profiles = [p for p, v in cfg.get("profiles", {}).items() if v.get("enabled", True)]
        global _bot_proc
        running = _bot_proc is not None and _bot_proc.poll() is None
        return render_template("run.html", portals=portals, profiles=profiles, running=running)

    @app.route("/api/stats")
    def api_stats():
        return jsonify({
            "summary": _db_stats(),
            "by_portal": _portal_stats(),
            "by_profile": _profile_stats(),
            "daily": _daily_stats(30),
        })

    @app.route("/api/export/csv")
    def export_csv():
        conn = _db()
        if not conn:
            return "No data", 404
        try:
            rows = conn.execute("""
                SELECT job_title, company, portal, profile, pay_rate,
                       status, applied_at, job_url, notes
                FROM applications ORDER BY applied_at DESC
            """).fetchall()
        finally:
            conn.close()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Job Title","Company","Portal","Profile","Pay Rate","Status","Applied At","Job URL","Notes"])
        for r in rows:
            writer.writerow(list(r))
        buf.seek(0)
        return Response(buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=applications.csv"})

    @app.route("/api/run/start", methods=["POST"])
    def start_bot():
        global _bot_proc
        with _bot_lock:
            if _bot_proc and _bot_proc.poll() is None:
                return jsonify({"ok": False, "msg": "Bot already running"})
            data    = request.json or {}
            portal  = data.get("portal", "")
            profile = data.get("profile", "")
            dry_run = data.get("dry_run", False)
            cmd = [sys.executable, str(BASE_DIR / "main.py")]
            if portal:  cmd += ["--portal", portal]
            if profile: cmd += ["--profile", profile]
            if dry_run: cmd.append("--dry-run")
            with _log_lock:
                _log_lines.clear()
            _bot_proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, cwd=str(BASE_DIR),
                env={**os.environ, "PYTHONPATH": str(BASE_DIR)},
            )
            def _reader():
                for line in _bot_proc.stdout:
                    with _log_lock:
                        _log_lines.append(line.rstrip())
                        if len(_log_lines) > 500:
                            _log_lines.pop(0)
            threading.Thread(target=_reader, daemon=True).start()
        return jsonify({"ok": True})

    @app.route("/api/run/stop", methods=["POST"])
    def stop_bot():
        global _bot_proc
        with _bot_lock:
            if _bot_proc and _bot_proc.poll() is None:
                _bot_proc.terminate()
                return jsonify({"ok": True, "msg": "Bot stopped"})
        return jsonify({"ok": False, "msg": "Bot not running"})

    @app.route("/api/run/status")
    def bot_status():
        global _bot_proc
        running = _bot_proc is not None and _bot_proc.poll() is None
        return jsonify({"running": running})

    @app.route("/api/run/logs")
    def bot_logs():
        sent = int(request.args.get("from", 0))
        def generate():
            global _bot_proc
            last_sent = sent
            while True:
                with _log_lock:
                    new_lines = _log_lines[last_sent:]
                    last_sent = len(_log_lines)
                for line in new_lines:
                    yield f"data: {json.dumps({'line': line})}\n\n"
                running = _bot_proc is not None and _bot_proc.poll() is None
                if not running and not new_lines:
                    yield f"data: {json.dumps({'done': True})}\n\n"
                    break
                import time; time.sleep(0.5)
        return Response(stream_with_context(generate()), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.route("/api/delete/<int:app_id>", methods=["DELETE"])
    def delete_app(app_id):
        conn = _db()
        if not conn:
            return jsonify({"ok": False})
        try:
            conn.execute("DELETE FROM applications WHERE id=?", (app_id,))
            conn.commit()
            return jsonify({"ok": True})
        finally:
            conn.close()

    return app
