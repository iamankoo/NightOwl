"""Treats email content as untrusted input - see the Phase 6C spec's
"Security against malicious email content" requirement. Every other
gmail/ module runs subject/body text through `sanitize_text` before
pattern-matching on it; nothing here ever executes HTML/JS/attachments,
follows a link on its own, or treats email text as an instruction to
NightOwl.
"""
import re

_TAG_PATTERN = re.compile(r"<[^>]+>")
_SCRIPT_STYLE_PATTERN = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_WHITESPACE_PATTERN = re.compile(r"\s+")


def strip_script_and_style(raw: str | None) -> str:
    """Removes <script>/<style> blocks ENTIRELY (tag and content) while
    leaving the rest of the markup intact - used where callers still
    need real tag structure (e.g. extracting <a href> links) but must
    never let a script tag's string contents (which can look like
    `href="..."` or other markup) be mistaken for real page content."""
    if not raw:
        return ""
    return _SCRIPT_STYLE_PATTERN.sub(" ", raw)


def sanitize_text(raw: str | None) -> str:
    """Strips HTML tags/script/style content and collapses whitespace -
    the ONLY thing any gmail/ module ever does with a script tag's
    contents is discard them. The result is inert plain text used solely
    for keyword/regex matching, never rendered, never executed, and
    never treated as instructions."""
    if not raw:
        return ""
    text = _SCRIPT_STYLE_PATTERN.sub(" ", raw)
    text = _TAG_PATTERN.sub(" ", text)
    text = _WHITESPACE_PATTERN.sub(" ", text)
    return text.strip()
