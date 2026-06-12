"""Job filtering — decides whether a job passes all criteria."""
import re
from typing import Optional, Tuple


def passes_filters(job: dict, cfg: dict) -> Tuple[bool, str]:
    """
    Returns (True, "") if job passes all filters.
    Returns (False, reason) if job should be skipped.
    """
    criteria = cfg.get("criteria", {})

    # --- Excluded keywords ---
    excluded = [kw.lower() for kw in criteria.get("excluded_keywords", [])]
    text_blob = " ".join([
        job.get("title", ""),
        job.get("description", ""),
        job.get("pay_info", ""),
    ]).lower()

    for kw in excluded:
        if kw in text_blob:
            return False, f"Excluded keyword: '{kw}'"

    # --- Contract type (C2C) ---
    # Some portals (Dice, Indeed, ZipRecruiter) are already filtered to
    # "Contract" employment type at the search level. For those, we trust
    # the pre-filter and only hard-reject jobs that explicitly ban C2C.
    # For portals without search-level filtering, require an explicit C2C mention.
    pre_filtered_portals = {"dice", "indeed", "ziprecruiter", "techfetch"}
    portal = job.get("portal", "")
    if portal in pre_filtered_portals:
        # Already contract-filtered — excluded keywords above are sufficient
        pass
    else:
        c2c_keywords = [ct.lower() for ct in criteria.get("contract_types", ["c2c"])]
        c2c_found = any(kw in text_blob for kw in c2c_keywords)
        if not c2c_found:
            return False, "No C2C / corp-to-corp mention"

    # --- Pay rate ---
    min_rate = criteria.get("min_hourly_rate", 65)
    if job.get("hourly_rate") is not None:
        if job["hourly_rate"] < min_rate:
            return False, f"Pay rate ${job['hourly_rate']}/hr < minimum ${min_rate}/hr"
    # If rate is unknown, let it through (we'll check manually)

    # --- Virtual interview ---
    # Strategy:
    #  1. ALWAYS reject if job explicitly requires in-person/onsite interview
    #  2. For pre-filtered contract portals (Dice, Indeed, ZipRecruiter): trust
    #     that contract roles have virtual interviews unless stated otherwise
    #  3. For other portals: require explicit remote/virtual signal
    interview_type = criteria.get("interview_type", "virtual").lower()
    if interview_type:
        in_person_terms = [
            "onsite interview", "on-site interview", "in-person interview",
            "face to face interview", "f2f interview",
            "interview in person", "must interview in person",
            "local candidates only", "must be local",
        ]
        if any(t in text_blob for t in in_person_terms):
            return False, "Requires in-person interview"

        # For contract-filtered portals, the above exclusion is sufficient
        if portal in pre_filtered_portals:  # dice, indeed, ziprecruiter, techfetch
            pass  # don't require explicit virtual keyword
        else:
            virtual_terms = [
                "virtual", "video interview", "video call", "zoom", "teams",
                "google meet", "skype", "webex", "remote interview",
                "phone interview", "phone screen",
            ]
            is_remote_job = any(w in text_blob for w in ["remote", "work from home", "wfh"])
            has_virtual_keyword = any(t in text_blob for t in virtual_terms)
            if not has_virtual_keyword and not is_remote_job:
                return False, "No virtual/remote interview signal"

    return True, ""


def extract_hourly_rate(text: str) -> Optional[float]:
    """Parse pay rate from job text. Returns $/hr as float or None."""
    if not text:
        return None

    # Match patterns like "$75/hr", "$75 per hour", "$75-$95/hr", "75/hr"
    patterns = [
        r'\$(\d+(?:\.\d+)?)\s*(?:[-–]\s*\$?\d+(?:\.\d+)?)?\s*(?:/\s*hr|per\s*hour)',
        r'(\d+(?:\.\d+)?)\s*(?:/\s*hr|per\s*hour)',
        r'\$(\d+(?:\.\d+)?)\s*hourly',
        r'(\d+(?:\.\d+)?)\s*(?:USD|usd)?\s*(?:/\s*hr)',
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            val = float(m.group(1))
            if 20 < val < 300:  # sanity bounds
                return val
    return None


def match_profile(job: dict, cfg: dict) -> Optional[str]:
    """Return best-matching profile name ('frontend'/'backend'/'fullstack') or None."""
    title_lower = job.get("title", "").lower()
    desc_lower = job.get("description", "").lower()[:2000]

    scores = {}
    for profile_name, profile_data in cfg.get("profiles", {}).items():
        if not profile_data.get("enabled", True):
            continue
        score = 0
        for kw in profile_data.get("title_keywords", []):
            if kw.lower() in title_lower:
                score += 3  # title match worth more
        for tech in profile_data.get("tech_stack", []):
            if tech.lower() in desc_lower:
                score += 1
        scores[profile_name] = score

    if not scores:
        return None
    best = max(scores, key=lambda k: scores[k])
    if scores[best] == 0:
        return None  # No profile matched at all
    return best
