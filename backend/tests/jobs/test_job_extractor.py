"""Real-browser tests for app/jobs/job_extractor.py against local fixture
pages - never a real job website."""
from app.jobs.job_extractor import JobDescriptionExtractor


async def test_extracts_json_ld_job_posting(browser_manager, fixture_server_url):
    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/job_posting_with_json_ld.html")

    extracted = await JobDescriptionExtractor().extract(page)

    assert extracted.source == "json_ld"
    assert extracted.company == "Acme Robotics"
    assert extracted.role_title == "Backend Engineer"
    assert "Backend Engineer" in extracted.description
    assert extracted.location == "Remote"
    assert extracted.employment_type == "FULL_TIME"
    assert extracted.salary is not None and "90000" in extracted.salary

    await context.close()


async def test_extracts_application_link_candidate(browser_manager, fixture_server_url):
    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/job_posting_with_json_ld.html")

    extracted = await JobDescriptionExtractor().extract(page)

    assert len(extracted.application_url_candidates) >= 1
    assert extracted.application_url_candidates[0].href.endswith("job_application_form.html")

    await context.close()


async def test_extracts_requirements_and_responsibilities_sections(browser_manager, fixture_server_url):
    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/job_posting_with_json_ld.html")

    extracted = await JobDescriptionExtractor().extract(page)

    assert extracted.requirements_text and "Python" in extracted.requirements_text
    assert extracted.responsibilities_text and "backend services" in extracted.responsibilities_text

    await context.close()


async def test_falls_back_to_dom_when_no_json_ld(browser_manager, fixture_server_url):
    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/job_posting_no_jsonld.html")

    extracted = await JobDescriptionExtractor().extract(page)

    assert extracted.source == "dom"
    assert extracted.company == "Beta Analytics"
    assert extracted.role_title == "Senior Data Scientist"
    assert extracted.description

    await context.close()


async def test_missing_company_and_role_returns_none_not_a_guess(browser_manager, fixture_server_url):
    context, page = await browser_manager.new_page()
    await page.goto(f"{fixture_server_url}/job_posting_missing_info.html")

    extracted = await JobDescriptionExtractor().extract(page)

    assert extracted.company is None
    assert extracted.role_title is None

    await context.close()
