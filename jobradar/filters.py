from __future__ import annotations

import re

# Matches "5 years", "5+ years", "3-5 years", "5 yrs"
_YEARS = re.compile(r"(\d+)\s*\+?\s*(?:-\s*\d+\s*)?(?:years?|yrs?)", re.I)

# Signals that a location is in the US (so we don't wrongly drop a US city that
# happens to contain an excluded substring). Uses real state codes, not a loose
# ", XX" pattern (which would also match ", UK" / ", ON").
_US_STATES = ("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI "
              "MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT "
              "VT VA WA WV WI WY DC").split()
_US_RE = re.compile(
    r"united states|\bu\.?s\.?a?\b|remote[ ,\-]*us\b|, (" + "|".join(_US_STATES) + r")\b",
    re.I,
)


def _us_signal(loc: str) -> bool:
    return bool(_US_RE.search(loc))


# The posting's location text must actually say "remote" — ATS isRemote flags are
# unreliable (often true for SF/NY-only roles), so we don't trust the boolean.
_REMOTE_RE = re.compile(r"\bremote\b|\banywhere\b|\bdistributed\b|work[ -]?from[ -]?home|\bwfh\b", re.I)

# "US-nationwide" tokens. If a location is ONLY these (nothing else survives), it's
# a nationwide/remote-US posting (e.g. "United States"), which we accept. A specific
# city tacked on ("New York, United States") leaves a remainder and is rejected.
_NATIONWIDE_RE = re.compile(
    r"\b(remote|anywhere|nationwide|flexible|usa?|u\.s\.a?\.?|united states(?: of america)?)\b", re.I)


def _us_nationwide(loc: str) -> bool:
    remainder = _NATIONWIDE_RE.sub(" ", loc)
    remainder = re.sub(r"[,\-/|().]", " ", remainder)
    return remainder.strip() == ""


# Built-in non-US countries/regions (and their big cities). A "remote" role naming
# any of these is not Remote-US, so it's rejected — unless a US signal is also
# present (e.g. "Remote US; Bogota"), which the caller checks separately.
_FOREIGN_RE = re.compile(
    r"\b("
    r"canada|toronto|vancouver|montreal|ontario|quebec|"
    r"united kingdom|u\.k\.|uk|england|scotland|wales|london|ireland|dublin|"
    r"germany|berlin|munich|france|paris|spain|madrid|barcelona|portugal|lisbon|"
    r"netherlands|amsterdam|belgium|switzerland|zurich|austria|italy|rome|milan|"
    r"sweden|stockholm|norway|denmark|finland|poland|romania|czech|hungary|greece|"
    r"turkey|ukraine|bulgaria|croatia|serbia|lithuania|latvia|estonia|"
    r"india|bengaluru|bangalore|hyderabad|mumbai|delhi|pune|gurgaon|chennai|noida|"
    r"china|beijing|shanghai|shenzhen|hong kong|taiwan|taipei|japan|tokyo|"
    r"korea|seoul|singapore|malaysia|indonesia|jakarta|thailand|bangkok|"
    r"vietnam|hanoi|philippines|manila|pakistan|bangladesh|sri lanka|"
    r"australia|sydney|melbourne|new zealand|auckland|"
    r"brazil|sao paulo|mexico|argentina|buenos aires|chile|santiago|"
    r"colombia|bogota|peru|lima|uruguay|ecuador|bolivia|costa rica|guatemala|"
    r"israel|tel aviv|uae|dubai|abu dhabi|egypt|cairo|nigeria|lagos|kenya|nairobi|"
    r"south africa|morocco|"
    r"europe|emea|apac|latam|middle east"
    r")\b", re.I)


def _any(patterns, text) -> bool:
    return any(re.search(p, text, re.I) for p in patterns)


def _min_years(desc: str):
    """Smallest explicit 'N years' requirement in the text, if any (coarse)."""
    yrs = [int(m.group(1)) for m in _YEARS.finditer(desc or "")]
    yrs = [y for y in yrs if y <= 25]  # ignore "founded 50 years ago" noise
    return min(yrs) if yrs else None


def location_ok(job, profile) -> bool:
    """A role passes if it is genuinely remote (the location text says so) and
    US-eligible, OR its location matches an accepted metro (e.g. the DC area).
    The ATS remote *flag* is ignored on purpose — it's true for many SF/NY-only
    roles, which is exactly the noise we want to drop."""
    inc = profile.get("location_include") or []      # remote/US terms + accepted metros
    exc = profile.get("location_exclude") or []       # foreign regions
    remote_ok = profile.get("remote_us_ok")
    if not inc and not remote_ok:
        return True

    loc = (job.location or "").lower()
    if not loc:
        return True  # unknown location -> defer (LLM / manual review)

    us = _us_signal(loc)
    foreign = (_any(exc, loc) or _FOREIGN_RE.search(loc)) and not us
    if foreign:
        return False

    # accepted metro keyword (the DC-area terms) -> hybrid/onsite OK
    if inc and _any(inc, loc):
        return True
    # remote-US: the word "remote" is present, or the location is US-nationwide only
    if remote_ok and (_REMOTE_RE.search(loc) or _us_nationwide(loc)):
        return True
    return False


def is_remote_location(loc: str) -> bool:
    """View helper: does this location read as remote (vs. an onsite metro)?"""
    loc = (loc or "").lower()
    return bool(_REMOTE_RE.search(loc) or _us_nationwide(loc))


def matches_rules(job, profile):
    """Cheap deterministic pre-filter. Returns (passed: bool, reason: str).

    Intentionally lenient — it trims obvious non-matches to cut LLM cost; the
    LLM gate (if enabled) does the precise judgment.
    """
    title = job.title.lower()

    inc = profile.get("title_include") or []
    if not inc:  # an unconfigured search matches nothing (rather than everything)
        return False, "no title_include configured"
    if not _any(inc, title):
        return False, "title not in include list"

    exc = profile.get("title_exclude") or []
    if exc and _any(exc, title):
        return False, "title matched exclude (seniority/role)"

    if not location_ok(job, profile):
        return False, "location not remote-US / target metro"

    dexc = profile.get("description_exclude") or []
    if dexc and _any(dexc, job.haystack()):
        return False, "description matched exclude"

    ymax = profile.get("yoe_max")
    if ymax is not None:
        yrs = _min_years(job.description)
        if yrs is not None and yrs > ymax + 1:  # slack; LLM refines the edge
            return False, f"requires ~{yrs}+ years"

    return True, "rules ok"
