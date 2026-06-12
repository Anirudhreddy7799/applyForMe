# ApplyForMe — Automated Job Application Bot

An open-source Playwright-based automation tool that searches and applies to C2C contract IT jobs on multiple job portals simultaneously. Configure once, run daily, and let it handle the repetitive application process while you focus on interview prep.

---

## Table of Contents

- [What It Does](#what-it-does)
- [Supported Portals](#supported-portals)
- [Key Features](#key-features)
- [Requirements](#requirements)
- [Quick Start (Mac)](#quick-start-mac)
- [Quick Start (Windows)](#quick-start-windows)
- [Configuration Guide](#configuration-guide)
  - [Personal Info](#1-personal-info)
  - [Claude AI](#2-claude-ai)
  - [Profiles (Frontend / Backend / Fullstack)](#3-profiles)
  - [Portals](#4-portals)
  - [Filters & Criteria](#5-filters--criteria)
  - [Email / OTP](#6-email--otp)
  - [Settings](#7-settings)
- [Resume Setup](#resume-setup)
- [Running the Bot](#running-the-bot)
  - [Web Dashboard (Recommended)](#web-dashboard-recommended)
  - [Command Line](#command-line)
- [OTP Portals — One-Time Session Login](#otp-portals--one-time-session-login)
- [Google Sheets Integration](#google-sheets-integration)
- [Dry Run Mode](#dry-run-mode)
- [Distributable Packages](#distributable-packages)
- [Project Structure](#project-structure)
- [Troubleshooting](#troubleshooting)

---

## What It Does

ApplyForMe logs into job portals with your credentials, searches for C2C contract positions matching your configured role profiles, filters out W2-only and non-qualifying jobs, and automatically submits applications with your resume. Every application (applied or failed) is recorded locally in SQLite and optionally synced to a Google Sheet.

**Typical workflow:**
1. Configure your personal info, resume paths, and portal credentials once.
2. Run the bot (dashboard UI or CLI).
3. Check the dashboard for stats, applied jobs, and logs.
4. View all applications in your Google Sheet in real time.

---

## Supported Portals

| Portal | Login Method | Status |
|---|---|---|
| **Dice** | Username + Password | ✅ Full auto-apply |
| **Indeed** | Email OTP | ✅ Full auto-apply |
| **ZipRecruiter** | Email OTP | ✅ Full auto-apply |
| **Monster** | Username + Password | ✅ Full auto-apply |
| **CareerBuilder** | Username + Password | ✅ Full auto-apply |
| **TechFetch** | Username + Password | ✅ Full auto-apply |
| **Glassdoor** | Email OTP | ✅ Full auto-apply |
| **LinkedIn** | Username + Password | ⚠️ Easy Apply only |

---

## Key Features

- **Multi-portal:** Runs all portals in a single command.
- **Multi-profile:** Separate resume and search keywords for Frontend, Backend, and Fullstack roles simultaneously.
- **Smart filtering:** Skips W2-only, in-person interview, clearance-required, and local-only postings automatically.
- **Rate filter:** Only applies to jobs meeting your minimum hourly rate (e.g., $65/hr+).
- **Dedup:** Never applies to the same job twice — tracks all applications in a local SQLite database.
- **OTP support:** Reads Gmail for email OTP codes automatically, so Indeed/ZipRecruiter/Glassdoor work hands-free.
- **Web dashboard:** Built-in Flask UI with stats charts, applications table, live bot runner, and config editor.
- **Google Sheets sync:** Every application logged to a shared spreadsheet in real time.
- **Stealth mode:** Uses Playwright with stealth patches to avoid bot detection.
- **Headless:** Runs without opening a visible browser window.
- **Distributable:** Build one-click installer packages for Mac and Windows to share with others.

---

## Requirements

- **Python 3.10+** — [python.org/downloads](https://www.python.org/downloads/)
- **pip** (comes with Python)
- Internet connection
- Accounts on the job portals you want to use

---

## Quick Start (Mac)

```bash
# 1. Clone the repo
git clone https://github.com/Anirudhreddy7799/applyForMe.git
cd applyForMe

# 2. Run the one-time setup script
bash setup.sh

# 3. Activate the virtual environment
source venv/bin/activate

# 4. Copy the example config and fill in your details
cp config/config.example.yaml config/config.yaml
# Edit config/config.yaml with your personal info, credentials, resume paths

# 5. Drop your resume(s) into the resumes/ folder

# 6. Launch the web dashboard
python dashboard.py
# Opens http://localhost:5050 automatically
```

The `setup.sh` script:
- Checks Python version (3.10+ required)
- Creates a Python virtual environment in `venv/`
- Installs all dependencies from `requirements.txt`
- Downloads and installs the Playwright Chromium browser
- Creates required directories (`logs/`, `screenshots/`, `data/`, `resumes/`)

---

## Quick Start (Windows)

1. Install **Python 3.10+** from [python.org](https://www.python.org/downloads/) — check **"Add Python to PATH"** during install.
2. Clone or download this repo.
3. Double-click **`build/windows/install.bat`** — it handles everything automatically.
4. A desktop shortcut **ApplyForMe** is created. Double-click it to open the dashboard.

Alternatively, from a Command Prompt:
```bat
cd applyForMe
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python -m playwright install chromium
copy config\config.example.yaml config\config.yaml
REM Edit config\config.yaml, then:
venv\Scripts\python dashboard.py
```

---

## Configuration Guide

All settings live in **`config/config.yaml`**. Start by copying the example:

```bash
cp config/config.example.yaml config/config.yaml
```

You can also edit everything from the **Config tab** in the web dashboard.

---

### 1. Personal Info

```yaml
personal:
  first_name: John
  last_name: Doe
  email: john.doe@gmail.com
  phone: "555-867-5309"
  linkedin_url: https://linkedin.com/in/johndoe
  github_url: https://github.com/johndoe
  location:
    city: Austin
    state: TX
    zip: "78701"
    country: USA
  authorized_to_work: true    # Are you legally authorized to work in the US?
  require_sponsorship: false  # Do you need visa sponsorship?
  pronouns: he/him
```

These values are used to auto-fill application form fields (name, phone, location, work authorization, etc.).

---

### 2. Claude AI

```yaml
claude_api_key: "sk-ant-..."
```

Optional. If provided, Claude generates tailored cover letters and answers free-text application questions intelligently. Get a key at [console.anthropic.com](https://console.anthropic.com). Leave blank to use the generic `cover_letter_template` instead.

```yaml
cover_letter_template: |
  I am a skilled software developer with extensive experience in modern web technologies.
  I am interested in C2C contract opportunities and available for virtual interviews.
  Please find my resume attached for your review.
```

---

### 3. Profiles

You can run up to 3 job profiles simultaneously. Each has its own resume, search queries, and title keywords.

```yaml
profiles:
  frontend:
    enabled: false             # Set true to activate this profile
    resume_path: resumes/frontend_resume.pdf
    years_experience: "8"
    title_keywords:
      - react developer
      - frontend developer
      - ui engineer
    tech_stack:
      - React
      - TypeScript
      - Next.js
    search_queries:
      - React developer C2C contract remote
      - Frontend developer corp to corp

  backend:
    enabled: true
    resume_path: resumes/backend_resume.pdf
    years_experience: "10"
    title_keywords:
      - backend developer
      - java developer
      - node.js developer
    search_queries:
      - Backend developer corp to corp remote
      - Java developer contract C2C

  fullstack:
    enabled: true
    resume_path: resumes/fullstack_resume.pdf
    years_experience: "10"
    title_keywords:
      - full stack developer
      - software engineer
      - mern developer
    search_queries:
      - Full stack developer C2C contract remote
      - MERN developer corp to corp
```

**Tips:**
- Set `enabled: false` for any profile you don't want to run.
- `resume_path` can be relative (from project root) or absolute (`/Users/you/resumes/backend.pdf`).
- `title_keywords` are matched against job titles to assign incoming jobs to the right profile.
- `search_queries` are the actual text typed into each portal's search box.

---

### 4. Portals

```yaml
portals:
  dice:
    enabled: true
    username: you@email.com
    password: YourPassword123

  linkedin:
    enabled: false
    username: you@email.com
    password: YourPassword123

  indeed:
    enabled: true
    auth_method: otp           # Logs in via email OTP — no password needed
    username: you@email.com
    session_file: data/sessions/indeed_session.json

  ziprecruiter:
    enabled: true
    auth_method: otp
    username: you@email.com
    session_file: data/sessions/ziprecruiter_session.json

  glassdoor:
    enabled: true
    auth_method: otp
    username: you@email.com
    session_file: data/sessions/glassdoor_session.json

  techfetch:
    enabled: true
    username: you@email.com
    password: YourPassword123

  monster:
    enabled: true
    username: you@email.com
    password: YourPassword123

  careerbuilder:
    enabled: true
    username: you@email.com
    password: YourPassword123
```

**OTP portals (Indeed, ZipRecruiter, Glassdoor):** These portals send a one-time code to your email. You need to run a one-time session save before the bot can log in automatically — see [OTP Portals](#otp-portals--one-time-session-login).

---

### 5. Filters & Criteria

The bot uses these rules to decide whether to apply to a job:

```yaml
criteria:
  contract_types:
    - C2C
    - Corp to Corp
    - Contract

  min_hourly_rate: 65     # Skip jobs paying less than $65/hr
  max_hourly_rate: 200

  work_modes:
    - remote
    - hybrid
    - onsite             # Remove this if you want remote-only

  interview_type: virtual  # Skips jobs requiring in-person interviews

  excluded_keywords:       # Jobs containing ANY of these are skipped
    - W2 only
    - W-2 only
    - No C2C
    - No Corp to Corp
    - US Citizen only
    - Clearance required
    - Security clearance
    - onsite interview
    - in-person interview
    - local candidates only
    - locals only
```

**How to customize:**
- Add keywords to `excluded_keywords` for any job types you want to skip.
- Adjust `min_hourly_rate` to your floor rate.
- Remove `onsite` from `work_modes` to only target remote/hybrid roles.

---

### 6. Email / OTP

Required for OTP portals (Indeed, ZipRecruiter, Glassdoor):

```yaml
email:
  gmail_address: you@gmail.com
  gmail_app_password: "xxxx xxxx xxxx xxxx"   # Google App Password (not your Gmail password)
  otp_poll_interval_seconds: 5
  otp_timeout_seconds: 90
```

**How to get a Gmail App Password:**
1. Go to [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)
2. Select **Mail** + your device
3. Copy the 16-character code (e.g., `abcd efgh ijkl mnop`)
4. Paste it into `gmail_app_password` above

> Your regular Gmail password does NOT work here. You must use an App Password.

---

### 7. Settings

```yaml
settings:
  headless: true           # true = no browser window (recommended for daily use)
                           # false = shows the browser (useful for debugging)
  max_jobs_per_run: 100    # Total applications cap across all portals per run
  max_jobs_per_portal: 30  # Max applications per portal per run
  delay_min_seconds: 3     # Min random delay between applications (anti-bot)
  delay_max_seconds: 8     # Max random delay between applications
  retry_failed: true       # Retry jobs that failed on previous runs
  screenshot_on_error: true # Save a screenshot when an error occurs (saved to screenshots/)
  dry_run: false           # true = search & filter only, never actually apply
  skip_already_applied: true  # Never apply to the same job twice
  log_level: INFO          # DEBUG, INFO, WARNING, ERROR
```

---

### Answers (Form Auto-fill)

```yaml
answers:
  years_experience: "10"
  highest_education: Masters degree
  field_of_study: Computer science
  graduation_year: "2023"
  current_employer: Your Company LLC
  willing_to_relocate: true
  start_availability: 2 weeks
  desired_hourly_rate: "65"
  gender: Male
  ethnicity: ""
  disability_status: "No"
  veteran_status: "No"
```

These answers are used to fill standard application questions automatically.

---

## Resume Setup

Place your resume files in the `resumes/` folder:

```
resumes/
├── backend_resume.pdf
├── frontend_resume.pdf
└── fullstack_resume.pdf
```

Then update the paths in `config.yaml`:

```yaml
profiles:
  backend:
    resume_path: resumes/backend_resume.pdf
  frontend:
    resume_path: resumes/frontend_resume.pdf
  fullstack:
    resume_path: resumes/fullstack_resume.pdf
```

**Supported formats:** PDF (recommended), DOCX  
**Tips:**
- Keep files under 5 MB
- Use ATS-friendly format: no tables with merged cells, no images, no headers/footers with text boxes
- PDF works on all portals; DOCX may fail on some

---

## Running the Bot

### Web Dashboard (Recommended)

```bash
source venv/bin/activate   # Mac/Linux
# or: venv\Scripts\activate  (Windows)

python dashboard.py
```

Opens `http://localhost:5050` in your browser automatically.

**Dashboard pages:**
- **Dashboard** — Stats overview, charts by portal and profile, recent applications list
- **Jobs** — Full paginated table of all applications with search/filter; export to CSV
- **Run Bot** — Start/stop the bot, choose portal and profile, view live logs
- **Config** — Edit all settings through a tabbed UI (no YAML editing needed)

### Command Line

```bash
source venv/bin/activate

# Run all enabled portals and profiles
python main.py

# Dry run — search and filter only, don't apply
python main.py --dry-run

# Target a single portal
python main.py --portal dice
python main.py --portal indeed
python main.py --portal ziprecruiter

# Target a single profile
python main.py --profile backend
python main.py --profile fullstack

# Combine portal and profile
python main.py --portal dice --profile backend

# View application stats in the terminal
python main.py --stats
```

---

## OTP Portals — One-Time Session Login

Indeed, ZipRecruiter, and Glassdoor use email OTP (one-time password) instead of a password. You need to do a one-time interactive login to save a browser session. After that, the bot reuses the session automatically.

```bash
source venv/bin/activate

# Save session for Indeed
python main.py --save-session indeed

# Save session for ZipRecruiter
python main.py --save-session ziprecruiter

# Save session for Glassdoor
python main.py --save-session glassdoor
```

**What happens:**
1. A real browser window opens and navigates to the portal's login page.
2. Enter your email and complete the OTP login manually.
3. Once logged in, close the browser — the session is saved to `data/sessions/`.
4. Future bot runs use the saved session (no OTP needed again until it expires).

**Check session status:**
```bash
python main.py --sessions
```

Sessions typically last 30–90 days depending on the portal.

---

## Google Sheets Integration

Every application can be automatically logged to a Google Sheet in real time.

### Setup (one-time, ~5 minutes)

**Step 1 — Create a Google Cloud service account:**
1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a new project (or reuse one)
3. Enable **Google Sheets API** and **Google Drive API**
4. Go to **APIs & Services → Credentials → Create Credentials → Service Account**
5. Give it any name → click Done
6. Click the new service account → **Keys** tab → **Add Key → JSON** → Download
7. Save the downloaded file as **`config/google_service_account.json`**

**Step 2 — Create and share the sheet:**
1. Go to [sheets.google.com](https://sheets.google.com) and create a blank spreadsheet
2. Click **Share** → paste the service account email (found in the JSON file under `client_email`)
3. Set permission to **Editor** → click Send

**Step 3 — Connect:**
```bash
python main.py --setup-sheets
# Paste your sheet URL when prompted
```

From now on, every application is logged to the sheet automatically with columns:
`Date | Time | Job Title | Company | Portal | Profile | Location | Pay Rate | Status | Job URL | Description Preview`

---

## Dry Run Mode

Always do a dry run first to verify your filters are working correctly before sending real applications:

```bash
python main.py --dry-run
```

In dry run mode the bot:
- Logs into portals ✅
- Searches for jobs ✅
- Applies all filters ✅
- Shows which jobs would be applied to ✅
- Does **not** submit any application ✅

Once you're satisfied with the filter results, remove `--dry-run` (or set `dry_run: false` in config) to go live.

---

## Distributable Packages

Build installer packages to share ApplyForMe with teammates:

```bash
source venv/bin/activate

# Build both Mac and Windows zips
python build/package.py

# Mac only
python build/package.py --mac-only

# Windows only
python build/package.py --win-only

# Custom version number
python build/package.py --version 1.2.0
```

Output files in `dist/`:
- `dist/ApplyForMe-Mac-v1.0.0.zip`
- `dist/ApplyForMe-Windows-v1.0.0.zip`

**What's in the package:**
- All source code
- `install.sh` (Mac) / `install.bat` (Windows) — one-click installer
- Blank `config.yaml` template (all passwords/credentials stripped)
- `resumes/README.txt` — instructions for adding resume files

**What's NOT in the package (for security):**
- Your `config.yaml` with passwords
- Your `google_service_account.json`
- Your resume files
- Your local database and sessions

**Mac install:** Extract zip → run `bash install.sh` → creates `~/ApplyForMe` + desktop app  
**Windows install:** Extract zip → double-click `install.bat` → creates `C:\Users\you\ApplyForMe` + desktop shortcut

---

## Project Structure

```
applyForMe/
├── main.py                    # CLI entry point
├── dashboard.py               # Web dashboard launcher (python dashboard.py)
├── setup.sh                   # One-time Mac/Linux setup script
├── requirements.txt           # Python dependencies
│
├── config/
│   ├── config.yaml            # Your personal config (git-ignored)
│   └── config.example.yaml    # Blank template for new users
│
├── resumes/                   # Drop your resume files here (git-ignored)
│
├── src/
│   ├── config.py              # Config loader
│   ├── database.py            # SQLite application tracker
│   ├── filters.py             # C2C/rate/keyword filtering logic
│   ├── browser.py             # Playwright context factory (stealth)
│   ├── otp_reader.py          # Gmail IMAP OTP reader
│   ├── session_manager.py     # Saves/loads browser sessions for OTP portals
│   ├── sheets_tracker.py      # Google Sheets integration
│   ├── location_helper.py     # Location normalization
│   │
│   ├── scrapers/              # Job search per portal
│   │   ├── base.py
│   │   ├── dice.py
│   │   ├── indeed.py
│   │   ├── ziprecruiter.py
│   │   ├── linkedin.py
│   │   ├── monster.py
│   │   ├── careerbuilder.py
│   │   ├── techfetch.py
│   │   └── glassdoor.py
│   │
│   ├── applicators/           # Application submission per portal
│   │   ├── base.py
│   │   ├── dice.py
│   │   ├── indeed.py
│   │   ├── ziprecruiter.py
│   │   ├── linkedin.py
│   │   ├── monster.py
│   │   ├── careerbuilder.py
│   │   ├── techfetch.py
│   │   └── glassdoor.py
│   │
│   └── web/                   # Flask dashboard
│       ├── app.py
│       └── templates/
│           ├── base.html
│           ├── dashboard.html
│           ├── jobs.html
│           ├── run.html
│           └── config.html
│
├── data/                      # Runtime data (git-ignored)
│   ├── applications.db        # SQLite database
│   └── sessions/              # Saved browser sessions for OTP portals
│
├── logs/                      # Run logs (git-ignored)
├── screenshots/               # Error screenshots (git-ignored)
│
└── build/
    ├── package.py             # Distribution packager
    ├── mac/install.sh         # Mac installer script
    └── windows/install.bat    # Windows installer script
```

---

## Troubleshooting

### "Resume not found"
The bot can't find the resume file. Check that:
1. The file exists in the `resumes/` folder
2. The path in `config.yaml` exactly matches the filename (case-sensitive on Mac/Linux)
3. Example: if file is `resumes/My Resume.pdf`, set `resume_path: resumes/My Resume.pdf`

### "Login failed" on Dice / Monster / TechFetch
- Double-check your username and password in `config.yaml`
- Try logging in manually in a browser to confirm credentials
- Set `headless: false` in settings to watch the browser and see the error

### "No saved session" for Indeed / ZipRecruiter / Glassdoor
Run the one-time session setup:
```bash
python main.py --save-session indeed
```

### All applications are "Failed" or "Skipped"
1. Run with `--dry-run` first to check filter output
2. Set `headless: false` to watch the browser
3. Check `logs/` for the latest log file with full error details
4. Check `screenshots/` for any error screenshots

### Port 5050 already in use
```bash
python dashboard.py --port 8080
```

### "ModuleNotFoundError"
Make sure you activated the virtual environment:
```bash
source venv/bin/activate   # Mac/Linux
venv\Scripts\activate      # Windows
```

### Google Sheets not logging
1. Confirm `config/google_service_account.json` exists
2. Confirm the sheet is shared with the service account email (Editor access)
3. Re-run: `python main.py --setup-sheets`

---

## Security Notes

- `config/config.yaml` contains your passwords — it is **git-ignored** and never committed.
- `config/google_service_account.json` is also **git-ignored**.
- Distribution packages automatically strip all credentials before packaging.
- Never share your `config.yaml` or service account JSON.

---

## License

MIT License — free to use, modify, and distribute.

---

*Built with [Playwright](https://playwright.dev/python/), [Flask](https://flask.palletsprojects.com/), [gspread](https://docs.gspread.org/), and [Rich](https://github.com/Textualize/rich).*
