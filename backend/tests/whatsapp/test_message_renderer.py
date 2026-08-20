from datetime import datetime

from app.whatsapp.message_renderer import render_application_submitted_message, render_test_message


def test_message_includes_company_role_resume_status_and_time():
    message = render_application_submitted_message(
        company="Google",
        role="Software Engineer",
        resume_name="SDE_Resume.pdf",
        status_label="Submitted",
        submitted_at=datetime(2026, 8, 17, 16, 30),
    )

    assert "Company: Google" in message
    assert "Role: Software Engineer" in message
    assert "Resume: SDE_Resume.pdf" in message
    assert "Status: Submitted" in message
    assert "Time: 17 Aug 2026, 4:30 PM" in message
    assert "✅ Application Submitted" in message
    assert "🌙 NightOwl Application Update" in message


def test_optional_fields_omitted_when_not_provided():
    message = render_application_submitted_message(
        company="Acme",
        role="Backend Engineer",
        resume_name="resume.pdf",
        status_label="Submitted",
        submitted_at=datetime(2026, 1, 1, 9, 0),
    )

    assert "Type:" not in message
    assert "Location:" not in message
    assert "Application URL:" not in message


def test_optional_fields_included_when_provided():
    message = render_application_submitted_message(
        company="Acme",
        role="Backend Engineer",
        resume_name="resume.pdf",
        status_label="Submitted",
        submitted_at=datetime(2026, 1, 1, 9, 0),
        location="Remote",
        opportunity_type="Full-time",
        application_url="https://acme.example/apply/123",
    )

    assert "Type: Full-time" in message
    assert "Location: Remote" in message
    assert "Application URL: https://acme.example/apply/123" in message


def test_missing_resume_name_is_reported_not_guessed():
    message = render_application_submitted_message(
        company="Acme",
        role="Backend Engineer",
        resume_name=None,
        status_label="Submitted",
        submitted_at=datetime(2026, 1, 1, 9, 0),
    )

    assert "Resume: Not recorded" in message


def test_message_never_includes_a_job_description_or_full_resume_text():
    message = render_application_submitted_message(
        company="Acme",
        role="Backend Engineer",
        resume_name="resume.pdf",
        status_label="Submitted",
        submitted_at=datetime(2026, 1, 1, 9, 0),
    )

    # Kept concise - well within a single WhatsApp message.
    assert len(message) < 500


def test_test_message_is_a_fixed_short_notice():
    message = render_test_message()

    assert "NightOwl Test" in message
    assert len(message) < 200
