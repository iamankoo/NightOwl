from app.outreach.validator import DraftValidationInput, is_valid_email_syntax, validate_draft


def base_input(**overrides) -> DraftValidationInput:
    defaults = dict(
        recipient_email="recruiter@example.com",
        company_name="Acme",
        role_title="Backend Engineer",
        role_required=False,
        candidate_name="Ada Lovelace",
        unresolved_variables=[],
        availability_human_review_required=False,
        resume_required=False,
        resume_selected=False,
        template_selected=True,
    )
    defaults.update(overrides)
    return DraftValidationInput(**defaults)


def test_valid_draft_passes():
    result = validate_draft(base_input())

    assert result.is_valid is True
    assert result.errors == []


def test_invalid_email_syntax_is_rejected():
    result = validate_draft(base_input(recipient_email="not-an-email"))

    assert result.is_valid is False
    assert any("not a valid email" in e for e in result.errors)


def test_missing_company_is_rejected():
    result = validate_draft(base_input(company_name=""))

    assert result.is_valid is False


def test_missing_role_only_rejected_when_role_required():
    ok = validate_draft(base_input(role_title=None, role_required=False))
    bad = validate_draft(base_input(role_title=None, role_required=True))

    assert ok.is_valid is True
    assert bad.is_valid is False


def test_missing_candidate_name_is_rejected():
    result = validate_draft(base_input(candidate_name=""))

    assert result.is_valid is False


def test_unresolved_variables_are_rejected():
    result = validate_draft(base_input(unresolved_variables=["role.title"]))

    assert result.is_valid is False
    assert any("role.title" in e for e in result.errors)


def test_unresolved_availability_is_rejected():
    result = validate_draft(base_input(availability_human_review_required=True))

    assert result.is_valid is False


def test_missing_required_resume_is_rejected():
    result = validate_draft(base_input(resume_required=True, resume_selected=False))

    assert result.is_valid is False


def test_no_template_selected_is_rejected():
    result = validate_draft(base_input(template_selected=False))

    assert result.is_valid is False
    assert any("template" in e.lower() for e in result.errors)


def test_resume_not_required_when_not_requested():
    result = validate_draft(base_input(resume_required=False, resume_selected=False))

    assert result.is_valid is True


def test_email_syntax_helper():
    assert is_valid_email_syntax("a@b.com") is True
    assert is_valid_email_syntax("not-an-email") is False
    assert is_valid_email_syntax("") is False
