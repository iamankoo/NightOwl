"""Deterministic URL normalization for job-queue duplicate detection.

"https://x.com/job/1/?utm_source=x#apply" and "https://x.com/job/1"
normalize to the same value (trailing slash, tracking params, and
fragment all dropped) so they're recognized as the same job - but
meaningful query parameters (e.g. an actual job id passed as a query
string) are preserved, never blindly stripped.
"""
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING_PARAM_PREFIXES = ("utm_",)
_TRACKING_PARAMS = {"gclid", "fbclid", "msclkid", "ref", "referrer", "source", "igshid", "mc_cid", "mc_eid"}

# MySQL's index key length limit (see the model's comment on
# normalized_url) - matched here so a value that would fail to index is
# never silently produced.
MAX_NORMALIZED_LENGTH = 500


class InvalidJobURLError(Exception):
    """The supplied string isn't a usable http(s) URL."""


def normalize_url(url: str) -> str:
    if not url or not url.strip():
        raise InvalidJobURLError("URL must not be empty")

    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise InvalidJobURLError(f"{url!r} is not a valid http(s) URL")

    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()
    path = parts.path.rstrip("/") or "/"

    query_pairs = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in _TRACKING_PARAMS and not key.lower().startswith(_TRACKING_PARAM_PREFIXES)
    ]
    query_pairs.sort()
    query = urlencode(query_pairs)

    # Fragment is always dropped - #apply/#top never changes which job
    # this is.
    normalized = urlunsplit((scheme, netloc, path, query, ""))
    return normalized[:MAX_NORMALIZED_LENGTH]
