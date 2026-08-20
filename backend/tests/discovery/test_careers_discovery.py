"""Pure-function tests for careers-link ranking and external-ATS
recognition. classify_career_source is tested here with real ATS domain
strings (boards.greenhouse.io, jobs.lever.co, ...) rather than through a
live navigation, since a local test server cannot literally BE one of
those real external domains - see test_company_discovery_service.py for
the navigation-level "unsupported external domain -> review" coverage,
which this logic also backs.
"""
from app.discovery.careers_discovery import classify_career_source, rank_careers_links
from app.models.company import CareerSourceType


def test_rank_careers_links_prefers_exact_phrase_matches():
    links = [
        {"href": "https://acme.com/about", "text": "About"},
        {"href": "https://acme.com/careers", "text": "Careers"},
        {"href": "https://acme.com/contact", "text": "Contact"},
    ]
    ranked = rank_careers_links(links)
    assert len(ranked) == 1
    assert ranked[0].href == "https://acme.com/careers"


def test_rank_careers_links_recognizes_all_listed_phrases():
    phrases = [
        "Career",
        "Careers",
        "Jobs",
        "Join Us",
        "Work With Us",
        "Open Positions",
        "Open Roles",
        "Vacancies",
        "Opportunities",
        "We're Hiring",
        "Life at Acme",
    ]
    for phrase in phrases:
        links = [{"href": "https://acme.com/x", "text": phrase}]
        ranked = rank_careers_links(links)
        assert ranked, f"{phrase!r} should be recognized as a careers-link phrase"


def test_rank_careers_links_drops_unrelated_links():
    links = [{"href": "https://acme.com/about", "text": "About"}]
    assert rank_careers_links(links) == []


def test_rank_careers_links_ignores_long_non_link_text():
    links = [{"href": "https://acme.com/x", "text": "Careers " * 20}]
    assert rank_careers_links(links) == []


def test_classify_career_source_official_domain():
    assert classify_career_source("https://acme.com/careers", "acme.com") == CareerSourceType.OFFICIAL_SITE
    assert classify_career_source("https://www.acme.com/careers", "acme.com") == CareerSourceType.OFFICIAL_SITE


def test_classify_career_source_recognizes_greenhouse():
    assert (
        classify_career_source("https://boards.greenhouse.io/acme", "acme.com") == CareerSourceType.GREENHOUSE
    )


def test_classify_career_source_recognizes_lever():
    assert classify_career_source("https://jobs.lever.co/acme", "acme.com") == CareerSourceType.LEVER


def test_classify_career_source_recognizes_workday():
    assert (
        classify_career_source("https://acme.wd1.myworkdayjobs.com/careers", "acme.com")
        == CareerSourceType.WORKDAY
    )


def test_classify_career_source_recognizes_ashby():
    assert classify_career_source("https://jobs.ashbyhq.com/acme", "acme.com") == CareerSourceType.ASHBY


def test_classify_career_source_recognizes_smartrecruiters():
    assert (
        classify_career_source("https://careers.smartrecruiters.com/Acme", "acme.com")
        == CareerSourceType.SMARTRECRUITERS
    )


def test_classify_career_source_rejects_unrecognized_external_domain():
    assert classify_career_source("https://random-job-board.example/acme", "acme.com") is None
