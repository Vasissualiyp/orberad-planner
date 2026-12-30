"""Making text from a source safe to keep and show."""

from __future__ import annotations

import re
import unicodedata
from html.parser import HTMLParser
from typing import Any

from agentctl_core.kernel import redact
from agentctl_core.kernel.text import one_line, strip_ansi

_LINK = re.compile(r"(?i)https?://")
_BLOCK = frozenset(
    {"address", "article", "blockquote", "br", "div", "dl", "dt", "dd", "footer", "h1", "h2", "h3"}
    | {"h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p", "pre", "section", "table"}
    | {"tr", "ul"}
)
_DROPPED = frozenset({"script", "style", "iframe"})
_EMAIL = re.compile(r"""[^@\s<>,;:"'()]+@[A-Za-z0-9.-]+""")
# Characters that reorder text on screen.
_BIDI = frozenset(
    map(chr, (0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)))
)


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.depth = 0
        self.pre = 0
        self.links: list[tuple[str, int]] = []  # (href, parts before the link text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {k: v or "" for k, v in attrs}
        if tag in _DROPPED:
            self.skip += 1
            return
        if tag in _BLOCK:
            self.parts.append("\n")
        if tag in ("ul", "ol"):
            self.depth += 1
        elif tag == "li":
            self.parts.append("  " * max(self.depth - 1, 0) + "- ")
        elif tag == "pre":
            self.pre += 1
        elif tag == "input" and values.get("type", "").lower() == "checkbox":
            self.parts.append("[x] " if "checked" in values else "[ ] ")
        elif tag == "a":
            self.links.append((values.get("href", "").strip(), len(self.parts)))

    def handle_endtag(self, tag: str) -> None:
        if tag in _DROPPED:
            self.skip = max(self.skip - 1, 0)
            return
        if tag in ("ul", "ol"):
            self.depth = max(self.depth - 1, 0)
        elif tag == "pre":
            self.pre = max(self.pre - 1, 0)
        elif tag == "a" and self.links:
            href, start = self.links.pop()
            shown = "".join(self.parts[start:]).strip()
            if _LINK.match(href) and shown != href:
                self.parts.append(f" ({href})" if shown else href)
        if tag in _BLOCK and tag != "li":
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.skip:
            return
        if not self.pre:
            data = re.sub(r"\s+", " ", data)
            if self.parts and self.parts[-1].endswith((" ", "\n")):
                data = data.lstrip(" ")
        self.parts.append(data)


def html_to_text(html: str, max_in: int = 65536) -> str:
    """Plain text of an HTML fragment. Only the first `max_in` characters are read."""
    parser = _Text()
    try:
        parser.feed(str(html or "")[:max_in])
        parser.close()
    except (AssertionError, ValueError):
        pass  # broken markup: keep what was read
    lines, blank = [], True
    for raw in "".join(parser.parts).split("\n"):
        line = raw.strip(" ")
        if line.startswith("- "):  # a nested list item keeps its indent
            line = " " * (len(raw) - len(raw.lstrip(" "))) + line
        if line or not blank:
            lines.append(line)
        blank = not line
    return "\n".join(lines).strip()


def _visible(s: str, keep: str = "") -> str:
    """Without control characters, lone surrogates and text-reordering characters."""
    return "".join(
        c
        for c in s
        if c in keep or (unicodedata.category(c) not in ("Cc", "Cs") and c not in _BIDI)
    )


def clean_line(s: Any, n: int) -> str:
    """One redacted line of at most n characters."""
    text = strip_ansi("" if s is None else str(s))
    text = _visible(one_line(text, len(text)))
    return redact.text(text)[:n]


def clean_block(s: Any, n: int) -> str:
    """Redacted text of several lines, at most n characters, "…" at the end when cut."""
    text = strip_ansi("" if s is None else str(s)).replace("\r\n", "\n")
    text = redact.text(_visible(text, keep="\n\t"))
    return text if len(text) <= n else text[: n - 1] + "…"


def mask_email(addr: str) -> str:
    """ "a***@example.com"; "" for anything that is not one address."""
    if not isinstance(addr, str) or not _EMAIL.fullmatch(addr):
        return ""
    local, _, domain = addr.partition("@")
    return f"{local[0]}***@{domain}"


def fence(text: str) -> str:
    """Inside a backtick fence longer than any run of backticks in the text."""
    longest = max((len(run) for run in re.findall("`+", text)), default=0)
    ticks = "`" * max(3, longest + 1)
    return f"{ticks}\n{text}\n{ticks}"
