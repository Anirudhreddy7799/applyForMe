#!/usr/bin/env python3
"""
ApplyForMe — Distribution Packager
Builds dist/ApplyForMe-Mac.zip and dist/ApplyForMe-Windows.zip

Usage:
    python build/package.py
    python build/package.py --mac-only
    python build/package.py --win-only
    python build/package.py --version 1.2.3
"""
import argparse
import io
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

# ── Paths ─────────────────────────────────────────────────────────────────────
BUILD_DIR  = Path(__file__).parent
BASE_DIR   = BUILD_DIR.parent
DIST_DIR   = BASE_DIR / "dist"
CONFIG_TPL = BASE_DIR / "config" / "config.yaml"

# ── Files and directories to always exclude ───────────────────────────────────
EXCLUDE_DIRS = {
    "venv", ".venv", "dist", "build", ".git", "__pycache__",
    ".pytest_cache", ".mypy_cache", "node_modules", ".tox",
    "data/sessions", ".DS_Store",
}

EXCLUDE_FILES = {
    "data/applications.db",
    "config/config.yaml",       # replaced with blank template
    ".env",
    ".env.local",
    "*.pyc",
    "*.pyo",
    "*.egg-info",
    ".DS_Store",
    "Thumbs.db",
    "desktop.ini",
    "*.log",
}

EXCLUDE_PATTERNS = [
    re.compile(r"^data/sessions/"),
    re.compile(r"^resumes/.+\.(pdf|docx|doc)$", re.IGNORECASE),
    re.compile(r"\.pyc$"),
    re.compile(r"\.pyo$"),
    re.compile(r"__pycache__"),
    re.compile(r"^\.git/"),
    re.compile(r"^venv/"),
    re.compile(r"^dist/"),
    re.compile(r"^build/"),
    re.compile(r"\.log$"),
]


def should_exclude(rel_path: str) -> bool:
    """Return True if the given relative path should be excluded from the zip."""
    parts = Path(rel_path).parts

    # Check excluded directory names in path components
    for part in parts:
        if part in EXCLUDE_DIRS:
            return True

    # Check exact file exclusions
    filename = Path(rel_path).name
    for excl in EXCLUDE_FILES:
        if excl.startswith("*"):
            if filename.endswith(excl[1:]):
                return True
        elif rel_path == excl or filename == excl:
            return True

    # Check regex patterns
    for pat in EXCLUDE_PATTERNS:
        if pat.search(rel_path.replace(os.sep, "/")):
            return True

    return False


def blank_config_yaml() -> str:
    """
    Return a config.yaml with all passwords, API keys, and email fields blanked.
    Starts from the template if it exists, otherwise generates a minimal default.
    """
    if CONFIG_TPL.exists():
        content = CONFIG_TPL.read_text(encoding="utf-8")
    else:
        content = ""

    if not content.strip():
        # Generate a minimal default config
        return """\
personal:
  first_name: ""
  last_name: ""
  email: ""
  phone: ""
  linkedin_url: ""
  github_url: ""
  location:
    city: ""
    state: ""
    zip: ""
    country: USA
  authorized_to_work: true
  require_sponsorship: false

claude_api_key: ""
cover_letter_template: ""

answers:
  years_experience: "8"
  highest_education: "Bachelor's"
  field_of_study: "Computer Science"
  desired_hourly_rate: "85"
  current_employer: "Self-employed"
  start_availability: "Immediately"

criteria:
  min_hourly_rate: 65
  max_hourly_rate: 200
  excluded_keywords:
    - "W2 only"
    - "No C2C"
    - "No corp-to-corp"
    - "Security clearance required"
    - "TS/SCI"

profiles:
  frontend:
    enabled: true
    resume_path: ""
    search_queries:
      - "React developer C2C remote"
      - "Frontend engineer contract"
  backend:
    enabled: true
    resume_path: ""
    search_queries:
      - "Node.js backend developer C2C"
      - "Python backend engineer remote"
  fullstack:
    enabled: true
    resume_path: ""
    search_queries:
      - "Full stack developer C2C"
      - "Full-stack engineer remote contract"

portals:
  dice:
    enabled: true
    username: ""
    password: ""
  indeed:
    enabled: false
    username: ""
    password: ""
  ziprecruiter:
    enabled: false
    username: ""
    password: ""
  glassdoor:
    enabled: false
    username: ""
    password: ""
  techfetch:
    enabled: false
    username: ""
    password: ""
  monster:
    enabled: false
    username: ""
    password: ""
  careerbuilder:
    enabled: false
    username: ""
    password: ""

email:
  gmail_address: ""
  gmail_app_password: ""

settings:
  headless: true
  dry_run: true
  max_jobs_per_run: 100
  max_jobs_per_portal: 30
  delay_min_seconds: 3
  delay_max_seconds: 8
  skip_already_applied: true
  log_level: INFO
"""

    # Blank sensitive fields using regex substitutions
    sensitive_patterns = [
        # password fields
        (re.compile(r'^(\s*password\s*:\s*)".+"', re.MULTILINE),     r'\1""'),
        (re.compile(r"^(\s*password\s*:\s*)'.+'", re.MULTILINE),     r"\1''"),
        (re.compile(r'^(\s*password\s*:\s*)\S+', re.MULTILINE),      r'\1""'),
        # API keys
        (re.compile(r'^(\s*claude_api_key\s*:\s*)".+"', re.MULTILINE), r'\1""'),
        (re.compile(r"^(\s*claude_api_key\s*:\s*)'.+'", re.MULTILINE), r"\1''"),
        (re.compile(r'^(\s*claude_api_key\s*:\s*)\S+', re.MULTILINE),  r'\1""'),
        # Gmail app password
        (re.compile(r'^(\s*gmail_app_password\s*:\s*)".+"', re.MULTILINE), r'\1""'),
        (re.compile(r"^(\s*gmail_app_password\s*:\s*)'.+'", re.MULTILINE), r"\1''"),
        (re.compile(r'^(\s*gmail_app_password\s*:\s*)\S+', re.MULTILINE),  r'\1""'),
        # Gmail address
        (re.compile(r'^(\s*gmail_address\s*:\s*)".+"', re.MULTILINE), r'\1""'),
        # personal email
        (re.compile(r'^(\s*email\s*:\s*)".+"', re.MULTILINE),        r'\1""'),
        # resume paths that point to actual files
        (re.compile(r'^(\s*resume_path\s*:\s*)".+"', re.MULTILINE),  r'\1""'),
        (re.compile(r"^(\s*resume_path\s*:\s*)'.+'", re.MULTILINE),  r"\1''"),
        (re.compile(r'^(\s*resume_path\s*:\s*)(?!"")\S+', re.MULTILINE), r'\1""'),
    ]

    for pattern, replacement in sensitive_patterns:
        content = pattern.sub(replacement, content)

    # Ensure dry_run is true in distributed config (safety default)
    content = re.sub(
        r'^(\s*dry_run\s*:\s*)false', r'\g<1>true',
        content, flags=re.MULTILINE
    )

    return content


def resumes_readme() -> str:
    return """\
# resumes/

Place your resume files in this folder.

## File naming convention (recommended):
  frontend_resume.pdf
  backend_resume.pdf
  fullstack_resume.pdf

## Supported formats:
  - PDF (strongly recommended — works on all portals)
  - DOCX (accepted by some portals)

## After adding your resumes:
  1. Open the dashboard: http://localhost:5000
  2. Go to Config → Profiles tab
  3. Enter the full path to each resume file
     - Mac example:    /Users/yourname/ApplyForMe/resumes/frontend_resume.pdf
     - Windows example: C:\\Users\\yourname\\ApplyForMe\\resumes\\frontend_resume.pdf

## Notes:
  - Keep file size under 5 MB per file
  - Use a plain, ATS-friendly PDF format (no images, no tables with merged cells)
  - Each profile (frontend / backend / fullstack) can have a different tailored resume
"""


def collect_files(base: Path) -> list[tuple[Path, str]]:
    """
    Walk the base directory and return (absolute_path, relative_path) tuples
    for all files that should be included.
    """
    result = []
    for root, dirs, files in os.walk(base):
        root_path = Path(root)
        rel_root = root_path.relative_to(base)

        # Prune excluded directories in-place
        dirs[:] = [
            d for d in dirs
            if not should_exclude(str(rel_root / d) + "/")
            and d not in EXCLUDE_DIRS
        ]

        for fname in files:
            rel_path = str(rel_root / fname).replace(os.sep, "/")
            if rel_path.startswith("./"):
                rel_path = rel_path[2:]
            if not should_exclude(rel_path):
                result.append((root_path / fname, rel_path))

    return result


def build_zip(
    platform: str,
    version: str,
    installer_src: Path,
    installer_dest_name: str,
) -> Path:
    """Build a distribution zip for the given platform."""
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    zip_name = f"ApplyForMe-{platform}-v{version}.zip"
    zip_path = DIST_DIR / zip_name
    prefix   = f"ApplyForMe/"   # all files inside zip share this top-level folder

    print(f"\nBuilding {zip_path.name}...")

    files = collect_files(BASE_DIR)
    print(f"  Collected {len(files)} source files")

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:

        # 1. Add source files
        for abs_path, rel_path in files:
            arc_name = prefix + rel_path
            zf.write(abs_path, arc_name)

        # 2. Add blanked config template
        blank_cfg = blank_config_yaml()
        zf.writestr(prefix + "config/config.yaml", blank_cfg)
        print("  Added blanked config/config.yaml")

        # 3. Add resumes placeholder README
        zf.writestr(prefix + "resumes/README.txt", resumes_readme())
        print("  Added resumes/README.txt placeholder")

        # 4. Add platform installer
        if installer_src.exists():
            zf.write(installer_src, prefix + installer_dest_name)
            print(f"  Added installer: {installer_dest_name}")
        else:
            print(f"  WARNING: Installer not found at {installer_src}")

        # 5. Add top-level README if present
        for readme_name in ["README.md", "README.txt", "README"]:
            readme_path = BASE_DIR / readme_name
            if readme_path.exists():
                zf.write(readme_path, prefix + readme_name)
                print(f"  Added {readme_name}")
                break

        # 6. Ensure empty required directories exist (zip markers)
        for empty_dir in ["data/", "data/sessions/", "logs/"]:
            marker = prefix + empty_dir + ".gitkeep"
            zf.writestr(marker, "")

    size_kb = zip_path.stat().st_size // 1024
    print(f"  Done — {zip_path} ({size_kb} KB)")
    return zip_path


def main():
    parser = argparse.ArgumentParser(
        description="Build ApplyForMe distribution zips for Mac and Windows."
    )
    parser.add_argument("--version",   default="1.0.0", help="Version string (default: 1.0.0)")
    parser.add_argument("--mac-only",  action="store_true", help="Build Mac zip only")
    parser.add_argument("--win-only",  action="store_true", help="Build Windows zip only")
    parser.add_argument("--output-dir", default=str(BASE_DIR / "dist"), help="Output directory for zips")
    args = parser.parse_args()

    global DIST_DIR
    DIST_DIR = Path(args.output_dir)

    build_mac = not args.win_only
    build_win = not args.mac_only

    print("=" * 60)
    print(f"  ApplyForMe Packager — v{args.version}")
    print(f"  Source:  {BASE_DIR}")
    print(f"  Output:  {DIST_DIR}")
    print("=" * 60)

    built = []

    if build_mac:
        mac_zip = build_zip(
            platform="Mac",
            version=args.version,
            installer_src=BUILD_DIR / "mac" / "install.sh",
            installer_dest_name="install.sh",
        )
        built.append(mac_zip)

    if build_win:
        win_zip = build_zip(
            platform="Windows",
            version=args.version,
            installer_src=BUILD_DIR / "windows" / "install.bat",
            installer_dest_name="install.bat",
        )
        built.append(win_zip)

    print("\n" + "=" * 60)
    print("  Build complete!")
    for z in built:
        size_mb = z.stat().st_size / (1024 * 1024)
        print(f"  {z.name}  ({size_mb:.1f} MB)")
    print("=" * 60)

    # Sanity check: warn if any zip is suspiciously small
    for z in built:
        if z.stat().st_size < 50_000:
            print(f"\n  WARNING: {z.name} is very small ({z.stat().st_size} bytes).")
            print("  Check that the source directory is correct.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
