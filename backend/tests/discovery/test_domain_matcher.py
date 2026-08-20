"""Pure-function tests for deterministic domain/company-identity
matching - the examples here are taken directly from the Phase 6B spec's
own stated expectations."""
from app.discovery.domain_matcher import (
    PageIdentitySignals,
    compute_confidence,
    content_signal_score,
    domain_label_score,
    registrable_label,
)


def test_registrable_label_strips_www_and_subdomains():
    assert registrable_label("microsoft.com") == "microsoft"
    assert registrable_label("www.microsoft.com") == "microsoft"
    assert registrable_label("microsoftjobs.example.com") == "example"
    assert registrable_label("boards.greenhouse.io") == "greenhouse"


def test_domain_label_score_exact_match_is_strong():
    assert domain_label_score("Microsoft", "microsoft.com") == 1.0
    assert domain_label_score("Microsoft", "www.microsoft.com") == 1.0


def test_domain_label_score_rejects_lookalike_subdomain():
    # "microsoftjobs.example.com" is NOT microsoft.com - the registrable
    # domain is example.com, an unrelated site that merely has
    # "microsoft" as a subdomain label.
    assert domain_label_score("Microsoft", "microsoftjobs.example.com") == 0.0


def test_domain_label_score_rejects_unrelated_domain_with_company_in_path():
    # "randomjobs.example.com/microsoft" - the DOMAIN is
    # randomjobs.example.com; the company name appearing in the PATH must
    # not influence domain identity at all (domain_label_score only ever
    # looks at the netloc, never the path).
    assert domain_label_score("Microsoft", "randomjobs.example.com") == 0.0


def test_domain_label_score_close_variant_gets_partial_credit():
    assert domain_label_score("Acme Robotics", "acmerobotics.io") == 1.0
    assert domain_label_score("Acme Robotics", "acme-robotics-inc.com") > 0.0


def test_domain_label_score_empty_inputs():
    assert domain_label_score("", "microsoft.com") == 0.0
    assert domain_label_score("Microsoft", "") == 0.0


def test_content_signal_score_matches_organization_name():
    signals = PageIdentitySignals(organization_name="Acme Robotics", title="Careers", site_name=None)
    assert content_signal_score("Acme Robotics", signals) == 1.0


def test_content_signal_score_no_match():
    signals = PageIdentitySignals(organization_name="Globex Corporation", title="Home", site_name=None)
    assert content_signal_score("Acme Robotics", signals) == 0.0


def test_content_signal_score_none_signals():
    assert content_signal_score("Acme Robotics", None) == 0.0


def test_compute_confidence_without_signals_is_domain_only():
    assert compute_confidence("Microsoft", "microsoft.com") == 1.0
    assert compute_confidence("Microsoft", "microsoftjobs.example.com") == 0.0


def test_compute_confidence_combines_domain_and_content():
    matching_signals = PageIdentitySignals(organization_name="Acme Robotics")
    assert compute_confidence("Acme Robotics", "acmerobotics.com", matching_signals) == 1.0

    mismatched_signals = PageIdentitySignals(organization_name="Globex Corporation")
    # Domain matches but page content doesn't - still well below a
    # cautious verification threshold (0.6 domain-only).
    score = compute_confidence("Acme Robotics", "acmerobotics.com", mismatched_signals)
    assert 0.0 < score < 0.7
