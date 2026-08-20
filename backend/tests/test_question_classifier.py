"""Classifier tests use a representative sample from masterquestion.txt's
55 categories - not all ~805 example questions (see Phase 4 instructions:
"Do NOT create 805 hardcoded tests"). Each case below exercises a
different category or a semantic-equivalence group.
"""
import pytest

from app.agents.schemas.question_answer import QuestionCategory
from app.agents.services.question_classifier import classify_question

CASES = [
    ("What is your full name?", QuestionCategory.PERSONAL_INFORMATION),
    ("What is your email address?", QuestionCategory.PERSONAL_INFORMATION),
    ("What is your current location?", QuestionCategory.ADDRESS_LOCATION),
    ("What is your GitHub profile?", QuestionCategory.LINKS),
    ("What is your graduation year?", QuestionCategory.EDUCATION),
    ("What is your CGPA?", QuestionCategory.EDUCATION),
    ("Which school did you attend?", QuestionCategory.SCHOOL_EDUCATION),
    ("Are you eligible for campus placement?", QuestionCategory.ACADEMIC_ELIGIBILITY),
    ("What is your current company?", QuestionCategory.EXPERIENCE),
    ("Where did you intern?", QuestionCategory.INTERNSHIP),
    ("What programming languages do you know?", QuestionCategory.TECHNICAL_SKILLS),
    ("Do you have experience with LLMs?", QuestionCategory.AI_ML),
    ("How many coding problems have you solved?", QuestionCategory.CODING_DSA),
    ("Describe your most significant project.", QuestionCategory.PROJECTS),
    ("Which position are you applying for?", QuestionCategory.JOB_PREFERENCES),
    ("When can you start?", QuestionCategory.AVAILABILITY),
    ("Are you willing to relocate?", QuestionCategory.RELOCATION),
    ("Are you legally authorized to work in this country?", QuestionCategory.WORK_AUTHORIZATION),
    ("What are your salary expectations?", QuestionCategory.SALARY),
    ("What is your notice period?", QuestionCategory.NOTICE_PERIOD),
    ("Why do you want to join our company?", QuestionCategory.COMPANY_SPECIFIC),
    ("Why are you interested in this role?", QuestionCategory.MOTIVATION),
    ("Which company value resonates with you?", QuestionCategory.COMPANY_VALUES),
    ("Tell us about a time you solved a difficult problem.", QuestionCategory.BEHAVIORAL),
    ("Have you led a team?", QuestionCategory.LEADERSHIP),
    ("Describe your teamwork experience.", QuestionCategory.TEAMWORK),
    ("What is your greatest strength?", QuestionCategory.STRENGTHS),
    ("What is your biggest weakness?", QuestionCategory.WEAKNESSES),
    ("Where do you see yourself in 5 years?", QuestionCategory.CAREER_GOALS),
    ("Do you plan to pursue an MBA?", QuestionCategory.HIGHER_EDUCATION),
    ("Which certifications do you have?", QuestionCategory.CERTIFICATIONS),
    ("What are your biggest achievements?", QuestionCategory.ACHIEVEMENTS),
    ("What are your extracurricular activities?", QuestionCategory.EXTRACURRICULAR),
    ("Have you contributed to open source?", QuestionCategory.OPEN_SOURCE),
    ("Have you published a research paper?", QuestionCategory.RESEARCH),
    ("Do you maintain a technical blog?", QuestionCategory.PUBLICATIONS),
    ("What is your gender?", QuestionCategory.SENSITIVE),
    ("What is your date of birth?", QuestionCategory.SENSITIVE),
    ("Are you willing to undergo background verification?", QuestionCategory.BACKGROUND_VERIFICATION),
    ("Are you bound by a non-compete agreement?", QuestionCategory.LEGAL_COMPLIANCE),
    ("Do you know anyone currently working at the company?", QuestionCategory.CONFLICT_OF_INTEREST),
    ("Have you applied to our company before?", QuestionCategory.PREVIOUS_APPLICATION),
    ("How did you hear about this job?", QuestionCategory.REFERRAL),
    ("How would you improve our product?", QuestionCategory.PRODUCT_BUSINESS),
    ("Why do you want to work at a startup?", QuestionCategory.STARTUP),
    ("Are you comfortable working remotely?", QuestionCategory.REMOTE_WORK),
    ("Are you comfortable working five days a week from office?", QuestionCategory.OFFICE_HYBRID),
    ("Are you comfortable with rotational shifts?", QuestionCategory.SHIFT_TIMING),
    ("What is your English proficiency?", QuestionCategory.LANGUAGES),
    ("What would you do if you missed a deadline?", QuestionCategory.SITUATIONAL),
    ("Tell us about yourself.", QuestionCategory.APPLICATION_ESSAY),
    ("Are you willing to sign a bond?", QuestionCategory.EMPLOYMENT_OFFER),
    ("Reference name?", QuestionCategory.REFERENCES),
    ("Do you certify that the information is correct?", QuestionCategory.FINAL_DECLARATION),
    ("Which technology are you weakest in?", QuestionCategory.RESUME_SPECIFIC),
    ("What is your favorite technology?", QuestionCategory.OTHER),
]


@pytest.mark.parametrize("question, expected", CASES)
def test_classify_question(question, expected):
    assert classify_question(question) == expected


@pytest.mark.parametrize(
    "variant",
    [
        "What is your university?",
        "Which university do you attend?",
        "What college are you studying at?",
        "Which institution are you enrolled in?",
    ],
)
def test_semantic_equivalents_map_to_same_category(variant):
    # Real forms phrase the same underlying question many ways - all of
    # these must resolve to the same category so the same deterministic
    # lookup handles all of them.
    assert classify_question(variant) == QuestionCategory.EDUCATION


@pytest.mark.parametrize(
    "variant",
    ["What is your CGPA/CPI?", "What is your GPA?", "What is your percentage?"],
)
def test_grading_system_variants_all_classify_as_education(variant):
    # Classified the same way, but deterministic_answers.py must never
    # convert between these scales - see test_deterministic_answers.py.
    assert classify_question(variant) == QuestionCategory.EDUCATION


def test_classify_question_is_case_insensitive():
    assert classify_question("WHAT IS YOUR EMAIL?") == QuestionCategory.PERSONAL_INFORMATION


def test_unseen_question_not_in_masterquestion_falls_through_to_other():
    # A phrasing that appears nowhere in masterquestion.txt must still be
    # classified (as OTHER) rather than rejected.
    assert (
        classify_question("If you were a kitchen appliance, which one would you be?")
        == QuestionCategory.OTHER
    )
