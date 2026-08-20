import uuid

from app.models.candidate_availability_rule import OpportunityType, WorkMode
from app.models.email_template import EmailTemplate, OutreachType
from app.outreach.template_selector import OutreachTemplateSelector


def make_template(**overrides) -> EmailTemplate:
    defaults = dict(
        id=uuid.uuid4(),
        name="Template",
        description=None,
        opportunity_type=None,
        outreach_type=OutreachType.RECRUITER_OUTREACH,
        work_mode=None,
        subject_template="Subject",
        body_template="Body",
        is_active=True,
        is_default=False,
    )
    defaults.update(overrides)
    return EmailTemplate(**defaults)


def test_exact_opportunity_and_work_mode_match_wins_over_wildcard():
    wildcard = make_template(name="wildcard")
    exact = make_template(name="exact", opportunity_type=OpportunityType.INTERNSHIP, work_mode=WorkMode.REMOTE)
    selector = OutreachTemplateSelector()

    result = selector.select(
        [wildcard, exact], OutreachType.RECRUITER_OUTREACH, OpportunityType.INTERNSHIP, WorkMode.REMOTE
    )

    assert result.template is exact
    assert result.ambiguous is False


def test_never_selects_a_template_of_a_different_outreach_type():
    follow_up = make_template(name="follow-up", outreach_type=OutreachType.FOLLOW_UP)
    selector = OutreachTemplateSelector()

    result = selector.select(
        [follow_up], OutreachType.JOB_APPLICATION, OpportunityType.FULL_TIME, WorkMode.REMOTE
    )

    assert result.template is None
    assert result.reason is not None


def test_falls_back_to_default_when_multiple_equal_matches_and_one_is_default():
    a = make_template(name="a", is_default=False)
    b = make_template(name="b", is_default=True)
    selector = OutreachTemplateSelector()

    result = selector.select([a, b], OutreachType.RECRUITER_OUTREACH, OpportunityType.FULL_TIME, WorkMode.REMOTE)

    assert result.template is b


def test_ambiguous_when_multiple_equal_matches_and_no_default():
    a = make_template(name="a")
    b = make_template(name="b")
    selector = OutreachTemplateSelector()

    result = selector.select([a, b], OutreachType.RECRUITER_OUTREACH, OpportunityType.FULL_TIME, WorkMode.REMOTE)

    assert result.template is None
    assert result.ambiguous is True
    assert set(result.candidates) == {a, b}


def test_explicit_template_id_overrides_automatic_selection():
    auto_match = make_template(name="auto", opportunity_type=OpportunityType.FULL_TIME, work_mode=WorkMode.REMOTE)
    explicit = make_template(name="explicit", outreach_type=OutreachType.FOLLOW_UP)
    selector = OutreachTemplateSelector()

    result = selector.select(
        [auto_match, explicit],
        OutreachType.RECRUITER_OUTREACH,
        OpportunityType.FULL_TIME,
        WorkMode.REMOTE,
        explicit_template_id=explicit.id,
    )

    assert result.template is explicit


def test_explicit_inactive_template_is_rejected():
    inactive = make_template(name="inactive", is_active=False)
    selector = OutreachTemplateSelector()

    result = selector.select(
        [inactive], OutreachType.RECRUITER_OUTREACH, OpportunityType.FULL_TIME, WorkMode.REMOTE,
        explicit_template_id=inactive.id,
    )

    assert result.template is None
    assert "not active" in result.reason


def test_inactive_templates_are_never_auto_selected():
    inactive = make_template(name="inactive", is_active=False)
    selector = OutreachTemplateSelector()

    result = selector.select([inactive], OutreachType.RECRUITER_OUTREACH, OpportunityType.FULL_TIME, WorkMode.REMOTE)

    assert result.template is None


def test_wrong_opportunity_type_template_is_never_a_candidate():
    internship_only = make_template(name="internship", opportunity_type=OpportunityType.INTERNSHIP)
    selector = OutreachTemplateSelector()

    result = selector.select(
        [internship_only], OutreachType.RECRUITER_OUTREACH, OpportunityType.FULL_TIME, WorkMode.ON_SITE
    )

    assert result.template is None
    assert result.candidates == []
