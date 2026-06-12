#!/usr/bin/env python3
"""
Job Application Bot
Usage:
  python main.py                          # Run full job search + apply cycle
  python main.py --dry-run                # Scrape & filter only, no actual applications
  python main.py --portal dice            # Only run one portal
  python main.py --profile frontend       # Only run one profile
  python main.py --stats                  # Show application stats
  python main.py --save-session indeed    # One-time OTP login for Indeed
  python main.py --save-session ziprecruiter  # One-time OTP login for ZipRecruiter
  python main.py --sessions               # Show saved session status
"""
import asyncio
import argparse
import logging
import sys
from pathlib import Path
from datetime import datetime

from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from rich.panel import Panel
from rich import print as rprint

from playwright.async_api import async_playwright

from src.config import load_config, get_enabled_profiles, get_enabled_portals, resolve_resume_path
from src.database import init_db, already_applied, record_application, get_stats, get_recent_applications
from src.filters import passes_filters, extract_hourly_rate, match_profile
from src.browser import new_context
from src.session_manager import save_session_interactive, session_exists, session_path, print_session_status
from src.sheets_tracker import log_application as sheets_log, setup_sheet, get_sheet_url, is_configured as sheets_configured

# Scrapers
from src.scrapers.dice import DiceScraper
from src.scrapers.linkedin import LinkedInScraper
from src.scrapers.indeed import IndeedScraper
from src.scrapers.ziprecruiter import ZipRecruiterScraper
from src.scrapers.techfetch import TechFetchScraper
from src.scrapers.monster import MonsterScraper
from src.scrapers.careerbuilder import CareerBuilderScraper
from src.scrapers.glassdoor import GlassdoorScraper

# Applicators
from src.applicators.dice import DiceApplicator
from src.applicators.linkedin import LinkedInApplicator
from src.applicators.indeed import IndeedApplicator
from src.applicators.ziprecruiter import ZipRecruiterApplicator
from src.applicators.techfetch import TechFetchApplicator
from src.applicators.monster import MonsterApplicator
from src.applicators.careerbuilder import CareerBuilderApplicator
from src.applicators.glassdoor import GlassdoorApplicator

console = Console()

SCRAPER_MAP = {
    "dice": DiceScraper,
    "linkedin": LinkedInScraper,
    "indeed": IndeedScraper,
    "ziprecruiter": ZipRecruiterScraper,
    "techfetch": TechFetchScraper,
    "monster": MonsterScraper,
    "careerbuilder": CareerBuilderScraper,
    "glassdoor": GlassdoorScraper,
}

APPLICATOR_MAP = {
    "dice": DiceApplicator,
    "linkedin": LinkedInApplicator,
    "indeed": IndeedApplicator,
    "ziprecruiter": ZipRecruiterApplicator,
    "techfetch": TechFetchApplicator,
    "monster": MonsterApplicator,
    "careerbuilder": CareerBuilderApplicator,
    "glassdoor": GlassdoorApplicator,
}


def setup_logging(level: str):
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler(sys.stdout),
        ],
    )
    logging.getLogger("playwright").setLevel(logging.WARNING)


def show_stats():
    stats = get_stats()
    recent = get_recent_applications(20)

    table = Table(title="Application Summary", show_header=True)
    table.add_column("Status")
    table.add_column("Count", justify="right")
    for status, count in stats.items():
        table.add_row(status, str(count))
    console.print(table)

    if recent:
        t2 = Table(title="Recent Applications", show_header=True)
        for col in ["Title", "Company", "Portal", "Profile", "Pay", "Status", "Date"]:
            t2.add_column(col)
        for r in recent:
            t2.add_row(
                r["job_title"] or "",
                r["company"] or "",
                r["portal"] or "",
                r["profile"] or "",
                r["pay_rate"] or "",
                r["status"] or "",
                (r["applied_at"] or "")[:10],
            )
        console.print(t2)


async def run(args):
    cfg = load_config()
    settings = cfg.get("settings", {})
    dry_run = args.dry_run or settings.get("dry_run", False)
    headless = settings.get("headless", True)
    max_total = settings.get("max_jobs_per_run", 100)
    max_per_portal = settings.get("max_jobs_per_portal", 30)

    portals = [args.portal] if args.portal else get_enabled_portals(cfg)
    profiles_to_run = [args.profile] if args.profile else get_enabled_profiles(cfg)

    console.print(Panel(
        f"[bold green]Job Application Bot[/bold green]\n"
        f"Portals: {', '.join(portals)}\n"
        f"Profiles: {', '.join(profiles_to_run)}\n"
        f"Target: {max_total} applications\n"
        f"Dry run: {'[yellow]YES[/yellow]' if dry_run else '[green]NO[/green]'}",
        title="Starting Run"
    ))

    total_applied = 0
    total_skipped = 0
    total_failed = 0

    async with async_playwright() as pw:
        for portal_name in portals:
            if total_applied >= max_total:
                break

            portal_cfg = cfg["portals"].get(portal_name, {})
            if not portal_cfg.get("enabled", True):
                continue

            console.rule(f"[bold blue]{portal_name.upper()}[/bold blue]")

            stored_session = None
            if portal_cfg.get("auth_method") == "otp":
                sp = session_path(portal_name)
                if sp.exists():
                    stored_session = str(sp)
                    console.print(f"  [dim]Using saved session for {portal_name}[/dim]")
                else:
                    console.print(
                        f"  [red]No saved session for {portal_name}.[/red] "
                        f"Run: [bold]python main.py --save-session {portal_name}[/bold]"
                    )
                    continue

            context = await new_context(pw, headless=headless, storage_state=stored_session)

            ScraperClass = SCRAPER_MAP.get(portal_name)
            ApplicatorClass = APPLICATOR_MAP.get(portal_name)
            if not ScraperClass:
                console.print(f"[yellow]No scraper for {portal_name}, skipping[/yellow]")
                continue

            scraper = ScraperClass(context, cfg)
            logged_in = await scraper.login()
            if not logged_in:
                console.print(f"[red]Login failed for {portal_name} — skipping portal[/red]")
                continue

            applicator = ApplicatorClass(context, cfg) if ApplicatorClass else None
            portal_applied = 0
            all_jobs = []

            for profile_name in profiles_to_run:
                profile_data = cfg["profiles"].get(profile_name, {})
                if not profile_data.get("enabled", True):
                    continue

                queries = profile_data.get("search_queries", [])
                for query in queries:
                    if portal_applied >= max_per_portal:
                        break
                    console.print(f"  [dim]Searching:[/dim] {query}")
                    jobs = await scraper.search_jobs(query, profile_name)
                    all_jobs.extend(jobs)
                    await asyncio.sleep(2)

            seen_ids = set()
            unique_jobs = []
            for j in all_jobs:
                if j["job_id"] not in seen_ids:
                    seen_ids.add(j["job_id"])
                    unique_jobs.append(j)

            console.print(f"  Found [bold]{len(unique_jobs)}[/bold] unique jobs on {portal_name}")

            for job in unique_jobs:
                if portal_applied >= max_per_portal:
                    break
                if total_applied >= max_total:
                    break

                if not job.get("hourly_rate"):
                    job["hourly_rate"] = extract_hourly_rate(
                        job.get("pay_info", "") + " " + job.get("description", "")
                    )

                if not job.get("profile"):
                    matched = match_profile(job, cfg)
                    if not matched:
                        total_skipped += 1
                        continue
                    job["profile"] = matched

                profile_name = job["profile"]

                if settings.get("skip_already_applied", True) and \
                   already_applied(job["job_id"], portal_name):
                    console.print(f"  [dim]Already applied: {job['title']} @ {job['company']}[/dim]")
                    total_skipped += 1
                    continue

                passed, reason = passes_filters(job, cfg)
                if not passed:
                    console.print(f"  [yellow]SKIP[/yellow] {job['title']} — {reason}")
                    total_skipped += 1
                    continue

                try:
                    resume_path = resolve_resume_path(cfg, profile_name)
                except FileNotFoundError as e:
                    console.print(f"  [red]{e}[/red]")
                    continue

                console.print(
                    f"  [green]APPLYING[/green] [{profile_name}] "
                    f"{job['title']} @ {job['company']} "
                    f"({job.get('pay_info','N/A')})"
                )

                if dry_run:
                    console.print("  [dim]  → dry run, skipping actual apply[/dim]")
                    total_applied += 1
                    portal_applied += 1
                    continue

                if not applicator:
                    console.print(f"  [yellow]  No applicator for {portal_name}[/yellow]")
                    continue

                success, notes = await applicator.apply(job, resume_path)

                status = "applied" if success else "failed"
                record_application(
                    job["job_id"], portal_name, profile_name,
                    job.get("title", ""), job.get("company", ""),
                    job.get("location", ""), job.get("pay_info", ""),
                    job.get("job_url", ""), status=status, notes=notes, raw_data=job
                )

                if success:
                    console.print(f"    [bold green]✓ Applied![/bold green] {notes}")
                    total_applied += 1
                    portal_applied += 1
                    sheets_log(job, "applied", notes)
                else:
                    console.print(f"    [red]✗ Failed:[/red] {notes}")
                    total_failed += 1
                    sheets_log(job, "failed", notes)

                import random
                delay_min = settings.get("delay_min_seconds", 3)
                delay_max = settings.get("delay_max_seconds", 8)
                await asyncio.sleep(random.uniform(delay_min, delay_max))

            await context.close()

    sheet_line = ""
    if sheets_configured():
        url = get_sheet_url()
        if url:
            sheet_line = f"\nSheet:    [link={url}]{url}[/link]"

    console.print(Panel(
        f"[bold green]Run Complete[/bold green]\n"
        f"Applied:  [green]{total_applied}[/green]\n"
        f"Skipped:  [yellow]{total_skipped}[/yellow]\n"
        f"Failed:   [red]{total_failed}[/red]"
        + sheet_line,
        title="Summary"
    ))


def main():
    parser = argparse.ArgumentParser(description="Job Application Bot")
    parser.add_argument("--dry-run", action="store_true", help="Scrape only, don't apply")
    parser.add_argument("--portal", help="Run only this portal")
    parser.add_argument("--profile", help="Run only this profile")
    parser.add_argument("--stats", action="store_true", help="Show application stats and exit")
    parser.add_argument("--save-session", metavar="PORTAL", help="Open a browser for manual OTP login")
    parser.add_argument("--sessions", action="store_true", help="Show saved session status")
    parser.add_argument("--setup-sheets", action="store_true", help="Connect to Google Sheet")
    parser.add_argument("--sheet-link", metavar="URL", help="Pass existing Google Sheet URL to --setup-sheets")
    parser.add_argument("--sheet-url", action="store_true", help="Print the Google Sheet URL")
    args = parser.parse_args()

    init_db()

    if args.stats:
        show_stats()
        return

    cfg = load_config()
    setup_logging(cfg.get("settings", {}).get("log_level", "INFO"))

    if args.sessions:
        portals = list(cfg.get("portals", {}).keys())
        print_session_status(portals)
        return

    if args.save_session:
        portal = args.save_session.lower()
        if portal not in cfg.get("portals", {}):
            print(f"Unknown portal: {portal}. Choose from: {list(cfg['portals'].keys())}")
            return
        asyncio.run(save_session_interactive(portal, cfg))
        return

    if args.setup_sheets:
        user_email = cfg.get("personal", {}).get("email", "")
        existing_url = args.sheet_link
        if not existing_url:
            print("\n  Steps:")
            print("    1. Go to https://sheets.google.com and create a blank spreadsheet")
            print("    2. Share it (Editor) with: applyforme@applyforme-498005.iam.gserviceaccount.com")
            print("    3. Copy the sheet URL from your browser")
            existing_url = input("\n  Paste Google Sheet URL (or press Enter to try auto-create): ").strip() or None
        url = setup_sheet(user_email, existing_url=existing_url)
        if url:
            print(f"\n  Your Google Sheet: {url}\n")
        return

    if args.sheet_url:
        url = get_sheet_url()
        if url:
            print(f"\n  Google Sheet: {url}\n")
        else:
            print("  Google Sheet not set up. Run: python main.py --setup-sheets")
        return

    asyncio.run(run(args))


if __name__ == "__main__":
    main()
