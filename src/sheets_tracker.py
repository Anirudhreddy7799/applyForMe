"""
Google Sheets integration — logs every application to a cloud spreadsheet.

Setup (one-time, ~3 minutes):
  1. Go to https://console.cloud.google.com
  2. Create a new project (or reuse one)
  3. Enable "Google Sheets API" and "Google Drive API"
  4. Go to APIs & Services → Credentials → Create Credentials → Service Account
  5. Give it any name, click Done
  6. Click on the new service account → Keys tab → Add Key → JSON → Download
  7. Save the downloaded file as  config/google_service_account.json
  8. Run:  python main.py --setup-sheets
     (Creates the sheet and gives you the link)

After setup, every applied job is automatically appended to the sheet.
"""
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

SHEET_TITLE = "ApplyForMe — Job Applications"
CREDENTIALS_PATH = Path(__file__).parent.parent / "config" / "google_service_account.json"

# Column headers (order matters — matches _row_values)
HEADERS = [
    "Date Applied",
    "Time Applied",
    "Job Title",
    "Company",
    "Portal",
    "Profile",
    "Location",
    "Pay Rate",
    "Status",
    "Job URL",
    "Job Description (preview)",
]


def _get_client():
    """Return an authenticated gspread client using the service account JSON."""
    import gspread
    from google.oauth2.service_account import Credentials

    scopes = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_file(str(CREDENTIALS_PATH), scopes=scopes)
    return gspread.authorize(creds)


def _get_service_account_email() -> str:
    """Read the service account email from the credentials file."""
    import json
    try:
        with open(CREDENTIALS_PATH) as f:
            data = json.load(f)
        return data.get("client_email", "")
    except Exception:
        return ""


def is_configured() -> bool:
    """Return True if the service account JSON exists."""
    return CREDENTIALS_PATH.exists()


def setup_sheet(user_email: str, existing_url: str = None) -> Optional[str]:
    """
    Connect to a Google Sheet. If existing_url is given, open that sheet.
    Otherwise try to find by title or create a new one.
    Returns the spreadsheet URL on success.
    """
    if not is_configured():
        print(f"\n  ERROR: Service account key not found at {CREDENTIALS_PATH}")
        print("  Follow the setup instructions at the top of src/sheets_tracker.py")
        return None

    try:
        gc = _get_client()

        if existing_url:
            sh = gc.open_by_url(existing_url)
            log.info(f"Opened existing sheet by URL: {sh.url}")
        else:
            try:
                sh = gc.open(SHEET_TITLE)
                log.info(f"Found existing sheet: {sh.url}")
            except Exception:
                sh = gc.create(SHEET_TITLE)
                log.info(f"Created new sheet: {sh.url}")

        # Ensure "Applications" worksheet exists with headers
        try:
            ws = sh.worksheet("Applications")
        except Exception:
            ws = sh.sheet1
            ws.update_title("Applications")

        # Add headers if sheet is empty
        if ws.row_count == 0 or not ws.row_values(1):
            ws.append_row(HEADERS, value_input_option="USER_ENTERED")
            try:
                ws.format("A1:K1", {
                    "textFormat": {"bold": True},
                    "backgroundColor": {"red": 0.18, "green": 0.38, "blue": 0.73},
                    "horizontalAlignment": "CENTER",
                })
                sh.batch_update({"requests": [{
                    "updateSheetProperties": {
                        "properties": {"sheetId": ws.id, "gridProperties": {"frozenRowCount": 1}},
                        "fields": "gridProperties.frozenRowCount",
                    }
                }]})
            except Exception:
                pass

        _save_sheet_id(sh.id)

        url = sh.url
        print(f"\n  Google Sheet ready:")
        print(f"  {url}")
        print(f"\n  Every applied job will be logged here in real time.")
        return url

    except Exception as e:
        log.error(f"Google Sheets setup error: {e}")
        print(f"\n  ERROR: {e}")
        return None


def _get_sheet_id_from_config() -> Optional[str]:
    """Read the saved Google Sheet ID from config/google_sheet_id.txt."""
    id_file = Path(__file__).parent.parent / "config" / "google_sheet_id.txt"
    if id_file.exists():
        return id_file.read_text().strip()
    return None


def _save_sheet_id(sheet_id: str):
    """Persist the sheet ID so future runs can find it."""
    id_file = Path(__file__).parent.parent / "config" / "google_sheet_id.txt"
    id_file.write_text(sheet_id)


def _get_or_create_sheet():
    """Return the Applications worksheet. Opens by saved ID, then by title, then raises."""
    gc = _get_client()

    sheet_id = _get_sheet_id_from_config()
    if sheet_id:
        try:
            sh = gc.open_by_key(sheet_id)
            try:
                return sh.worksheet("Applications")
            except Exception:
                return sh.sheet1
        except Exception:
            pass

    try:
        sh = gc.open(SHEET_TITLE)
        _save_sheet_id(sh.id)
        try:
            return sh.worksheet("Applications")
        except Exception:
            return sh.sheet1
    except Exception:
        pass

    raise RuntimeError(
        "Google Sheet not found. Run: python main.py --setup-sheets"
    )


def _row_values(job: dict, status: str, notes: str = "") -> list:
    """Build the row to append from a job dict."""
    now = datetime.now()
    desc = (job.get("description", "") or "")[:300].replace("\n", " ")
    return [
        now.strftime("%Y-%m-%d"),
        now.strftime("%H:%M:%S"),
        job.get("title", ""),
        job.get("company", ""),
        job.get("portal", "").capitalize(),
        job.get("profile", "").capitalize(),
        job.get("location", ""),
        job.get("pay_info", ""),
        status.capitalize(),
        job.get("job_url", ""),
        desc,
    ]


def log_application(job: dict, status: str, notes: str = "") -> bool:
    """
    Append one row to the Google Sheet for this application.
    Returns True on success, False on any error (never raises).
    """
    if not is_configured():
        return False

    try:
        ws = _get_or_create_sheet()
        row = _row_values(job, status, notes)
        ws.append_row(row, value_input_option="USER_ENTERED")
        log.info(f"Sheets: logged '{job.get('title','')}' [{status}]")
        return True
    except Exception as e:
        log.warning(f"Sheets: could not log application: {e}")
        return False


def get_sheet_url() -> Optional[str]:
    """Return the URL of the existing sheet, or None."""
    if not is_configured():
        return None
    try:
        gc = _get_client()
        sh = gc.open(SHEET_TITLE)
        return sh.url
    except Exception:
        try:
            sheet_id = _get_sheet_id_from_config()
            if sheet_id:
                gc = _get_client()
                sh = gc.open_by_key(sheet_id)
                return sh.url
        except Exception:
            pass
        return None
