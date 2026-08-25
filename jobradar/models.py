from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from html.parser import HTMLParser


def parse_ts(s):
    """ISO-ish date/datetime string -> epoch seconds (float), or None."""
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


class _HTMLText(HTMLParser):
    """Minimal HTML -> readable text (keeps line breaks, drops script/style)."""

    _BREAKS = {"br", "p", "li", "div", "tr", "h1", "h2", "h3", "h4", "ul", "ol"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in self._BREAKS:
            self._parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self._parts.append(data)

    def text(self) -> str:
        t = "".join(self._parts)
        t = re.sub(r"[ \t]+", " ", t)
        t = re.sub(r"\n\s*\n+", "\n", t)
        return t.strip()


def html_to_text(html: str | None) -> str:
    if not html:
        return ""
    if "<" not in html:  # already plain text
        return html.strip()
    p = _HTMLText()
    try:
        p.feed(html)
        return p.text()
    except Exception:
        return re.sub(r"<[^>]+>", " ", html).strip()


@dataclass
class Job:
    platform: str          # greenhouse | lever | ashby | adzuna
    company: str
    raw_id: str
    title: str
    url: str
    location: str = ""
    remote: bool | None = None
    description: str = ""
    posted_at: str | None = None

    @property
    def id(self) -> str:
        return f"{self.platform}:{self.company}:{self.raw_id}"

    @property
    def source(self) -> str:
        return f"{self.platform}:{self.company}"

    def haystack(self) -> str:
        return f"{self.title}\n{self.location}\n{self.description}".lower()
