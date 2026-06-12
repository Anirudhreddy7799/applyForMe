"""
Gmail IMAP OTP reader.

Polls the inbox for OTP emails from job portals and extracts the code.
Uses IMAP with an App Password — no OAuth2 setup required.

How to get an App Password:
  1. Go to myaccount.google.com
  2. Security → 2-Step Verification → App passwords
  3. Select "Mail" + "Mac" (or any device) → copy the 16-char code
  4. Paste in config.yaml under email.gmail_app_password
"""
import imaplib
import email
import re
import time
import logging
from datetime import datetime, timezone
from typing import Optional
from email.header import decode_header

log = logging.getLogger(__name__)

IMAP_HOST = "imap.gmail.com"
IMAP_PORT = 993

# Sender patterns per portal
PORTAL_SENDERS = {
    "indeed": ["indeed.com", "mail.indeed.com", "notifications.indeed.com"],
    "ziprecruiter": ["ziprecruiter.com", "mail.ziprecruiter.com"],
    "linkedin": ["linkedin.com", "notifications.linkedin.com"],
    "dice": ["dice.com", "dhigroupinc.com"],
    "glassdoor": ["glassdoor.com", "mail.glassdoor.com", "noreply@glassdoor.com"],
    "monster": ["monster.com", "mail.monster.com"],
    "careerbuilder": ["careerbuilder.com", "mail.careerbuilder.com"],
    "techfetch": ["techfetch.com", "mail.techfetch.com"],
}

# OTP code patterns (4-8 digit codes)
OTP_PATTERNS = [
    r'\b(\d{6})\b',          # 6-digit (most common)
    r'\b(\d{4})\b',          # 4-digit
    r'code[:\s]+(\d{4,8})',  # "code: 123456"
    r'is\s+(\d{4,8})\b',    # "your code is 123456"
    r':\s*(\d{4,8})\s',     # ": 123456 "
    r'\b(\d{8})\b',          # 8-digit
]


class OTPReader:

    def __init__(self, cfg: dict):
        email_cfg = cfg.get("email", {})
        self.gmail = email_cfg.get("gmail_address", "")
        self.app_password = email_cfg.get("gmail_app_password", "").replace(" ", "")
        self.poll_interval = email_cfg.get("otp_poll_interval_seconds", 5)
        self.timeout = email_cfg.get("otp_timeout_seconds", 90)

    def _is_configured(self) -> bool:
        return bool(self.gmail and self.app_password and self.app_password != "<FILL_IN>")

    def _connect(self) -> imaplib.IMAP4_SSL:
        mail = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
        mail.login(self.gmail, self.app_password)
        return mail

    def wait_for_otp(self, portal: str, sent_at: datetime = None) -> Optional[str]:
        """
        Poll Gmail until we find an OTP email from the portal.
        Returns the OTP code string, or None on timeout.

        sent_at: datetime when the login was triggered (to ignore older emails)
        """
        if not self._is_configured():
            log.warning("Gmail OTP reader not configured — set email.gmail_app_password in config.yaml")
            return None

        if sent_at is None:
            sent_at = datetime.now(timezone.utc)

        senders = PORTAL_SENDERS.get(portal.lower(), [])
        deadline = time.time() + self.timeout
        log.info(f"OTP reader: waiting for {portal} OTP in {self.gmail} (timeout {self.timeout}s)")

        while time.time() < deadline:
            try:
                otp = self._check_inbox(portal, senders, sent_at)
                if otp:
                    log.info(f"OTP reader: found code for {portal}: {otp}")
                    return otp
            except Exception as e:
                log.debug(f"OTP reader: inbox check failed: {e}")

            remaining = deadline - time.time()
            log.debug(f"OTP reader: waiting... ({int(remaining)}s left)")
            time.sleep(self.poll_interval)

        log.warning(f"OTP reader: timed out waiting for {portal} OTP")
        return None

    def _check_inbox(self, portal: str, senders: list, since: datetime) -> Optional[str]:
        """Check Gmail inbox for a recent OTP email."""
        mail = self._connect()
        try:
            mail.select("INBOX")

            # Search for recent unseen emails from any portal sender
            # IMAP doesn't support OR in a single sender search easily,
            # so we search by date and filter by sender in Python
            date_str = since.strftime("%d-%b-%Y")  # IMAP date format: 30-May-2026
            _, msg_ids = mail.search(None, f'(SINCE "{date_str}" UNSEEN)')

            ids = msg_ids[0].split() if msg_ids[0] else []
            log.debug(f"OTP reader: {len(ids)} unseen messages since {date_str}")

            for msg_id in reversed(ids):  # newest first
                _, msg_data = mail.fetch(msg_id, "(RFC822)")
                raw = msg_data[0][1]
                msg = email.message_from_bytes(raw)

                from_header = msg.get("From", "").lower()
                subject_raw = msg.get("Subject", "")
                subject = self._decode_header(subject_raw).lower()

                # Check if this email is from the right portal
                from_portal = any(s in from_header for s in senders)
                if not from_portal:
                    continue

                # Check it's OTP-related by subject
                otp_subjects = ["code", "verify", "verification", "sign in", "login", "otp", "confirm"]
                if not any(w in subject for w in otp_subjects):
                    continue

                log.debug(f"OTP reader: found OTP email from {from_header}: '{subject}'")

                # Extract OTP from subject first (faster)
                otp = self._extract_otp(subject)
                if otp:
                    return otp

                # Then try email body
                body = self._get_body(msg)
                otp = self._extract_otp(body)
                if otp:
                    return otp

            return None
        finally:
            try:
                mail.logout()
            except Exception:
                pass

    def _extract_otp(self, text: str) -> Optional[str]:
        """Extract numeric OTP code from text."""
        if not text:
            return None
        for pattern in OTP_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                code = match.group(1)
                # Basic sanity: 4-8 digits, not all same digit
                if 4 <= len(code) <= 8 and len(set(code)) > 1:
                    return code
        return None

    def _get_body(self, msg) -> str:
        """Extract plain text body from email."""
        body = ""
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain":
                    try:
                        body += part.get_payload(decode=True).decode("utf-8", errors="ignore")
                    except Exception:
                        pass
        else:
            try:
                body = msg.get_payload(decode=True).decode("utf-8", errors="ignore")
            except Exception:
                pass
        return body[:3000]

    def _decode_header(self, header: str) -> str:
        """Decode MIME-encoded email header."""
        parts = decode_header(header)
        result = ""
        for part, enc in parts:
            if isinstance(part, bytes):
                result += part.decode(enc or "utf-8", errors="ignore")
            else:
                result += str(part)
        return result
