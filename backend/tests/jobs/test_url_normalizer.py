"""Deterministic tests for app/jobs/url_normalizer.py."""
import pytest

from app.jobs.url_normalizer import InvalidJobURLError, normalize_url


def test_trailing_slash_is_normalized_away():
    assert normalize_url("https://example.com/job/123/") == normalize_url("https://example.com/job/123")


def test_utm_tracking_params_are_stripped():
    a = normalize_url("https://example.com/job/123?utm_source=linkedin&utm_medium=social")
    b = normalize_url("https://example.com/job/123")
    assert a == b


def test_known_tracking_params_are_stripped():
    a = normalize_url("https://example.com/job/123?gclid=abc&fbclid=xyz")
    b = normalize_url("https://example.com/job/123")
    assert a == b


def test_fragment_is_dropped():
    a = normalize_url("https://example.com/job/123#apply-section")
    b = normalize_url("https://example.com/job/123")
    assert a == b


def test_meaningful_query_params_are_preserved():
    a = normalize_url("https://example.com/jobs?id=123")
    b = normalize_url("https://example.com/jobs?id=456")
    assert a != b
    assert "id=123" in a


def test_query_param_order_does_not_matter():
    a = normalize_url("https://example.com/jobs?b=2&a=1")
    b = normalize_url("https://example.com/jobs?a=1&b=2")
    assert a == b


def test_scheme_and_host_are_lowercased():
    a = normalize_url("HTTPS://Example.COM/job/123")
    b = normalize_url("https://example.com/job/123")
    assert a == b


def test_different_paths_are_not_equal():
    assert normalize_url("https://example.com/job/123") != normalize_url("https://example.com/job/456")


def test_rejects_non_http_scheme():
    with pytest.raises(InvalidJobURLError):
        normalize_url("ftp://example.com/job/123")


def test_rejects_javascript_scheme():
    with pytest.raises(InvalidJobURLError):
        normalize_url("javascript:alert(1)")


def test_rejects_empty_string():
    with pytest.raises(InvalidJobURLError):
        normalize_url("")


def test_rejects_malformed_url():
    with pytest.raises(InvalidJobURLError):
        normalize_url("not a url at all")
