"""Deterministic (no-LLM) question classification.

Ordered keyword rules - the first matching category wins, most specific
patterns first. A miss just falls through to QuestionCategory.OTHER,
which the answering pipeline routes to contextual LLM generation - so a
classification miss never causes fabrication, only a possibly-avoidable
Ollama call. This trade-off (simple keyword rules over an LLM classifier
call) is deliberate: classification must never cost an Ollama round trip
on a CPU-only machine where a single call can take minutes.

The rule set's categories and phrasing are informed by
NightOwl/masterquestion.txt (a 55-category, ~805-example reference bank of
real application questions) - used here only as a *taxonomy reference* to
write generalizable keyword patterns, never as a literal list of
questions to match one-by-one. A question that appears nowhere in that
file, phrased in a way none of these patterns anticipate, still falls
through to OTHER and is still answered (via LLM or human review) - it is
never rejected as "not recognized".
"""
from app.agents.schemas.question_answer import QuestionCategory
from app.agents.services.knockout_evaluator import is_knockout_question
from app.services.answer_bank_service import normalize_question

_RULES: list[tuple[QuestionCategory, tuple[str, ...]]] = [
    (
        QuestionCategory.SENSITIVE,
        (
            "gender", "race", "ethnicity", "disability", "veteran", "date of birth",
            "marital status", "religion", "sexual orientation", "pregnan", "pronoun",
            "hispanic", "latino", "obc", "sc/st", "ews", "benchmark disability",
        ),
    ),
    (
        QuestionCategory.FINAL_DECLARATION,
        (
            "certify that the information", "agree to the privacy policy",
            "agree to the company's terms", "consent to data processing",
            "consent to background verification", "recruitment communications",
            "information provided accurate", "applicant privacy notice",
        ),
    ),
    (
        QuestionCategory.BACKGROUND_VERIFICATION,
        (
            "background verification", "background check", "verify your education",
            "verify your employment", "contact your previous employers",
            "contact your references", "provide educational documents",
            "provide employment documents", "ever been terminated",
        ),
    ),
    (
        QuestionCategory.LEGAL_COMPLIANCE,
        (
            "non-compete", "confidentiality agreement", "contractual obligation",
            "sign an nda", "comply with company policies", "convicted of an offense",
            "legally eligible to work",
        ),
    ),
    (
        QuestionCategory.CONFLICT_OF_INTEREST,
        (
            "relatives working at", "know anyone currently working", "previously worked for this company",
            "previously applied to this company", "currently interviewing with", "conflict of interest",
            "founder/co-founder", "side business", "currently employed elsewhere",
        ),
    ),
    (
        QuestionCategory.PREVIOUS_APPLICATION,
        ("applied to our company before", "interview with us before", "previously worked for us"),
    ),
    (
        QuestionCategory.REFERRAL,
        ("hear about this job", "referred by an employee", "employee id", "placement cell", "job portal", "career fair"),
    ),
    (
        QuestionCategory.EMPLOYMENT_OFFER,
        (
            "accept the proposed salary", "sign a bond", "sign a service agreement",
            "accept the joining location", "complete the probation period",
        ),
    ),
    (
        QuestionCategory.REFERENCES,
        ("professional reference", "reference name", "reference designation", "reference company", "reference email"),
    ),
    (
        QuestionCategory.RESUME_SPECIFIC,
        (
            "everything on your resume", "gap in your resume", "cgpa low", "academic scores inconsistent",
            "so many projects", "github code original", "technology are you strongest",
            "technology are you weakest",
        ),
    ),
    (QuestionCategory.SALARY, ("salary", "compensation", "pay expectation", "ctc", "joining bonus")),
    (QuestionCategory.NOTICE_PERIOD, ("notice period",)),
    (
        QuestionCategory.WORK_AUTHORIZATION,
        (
            "work authorization", "authorized to work", "visa", "sponsorship", "legally eligible",
            "right to work", "work permit", "permanent residency", "citizenship in the country",
        ),
    ),
    (
        QuestionCategory.SHIFT_TIMING,
        ("rotational shift", "night shift", "working weekends", "working holidays", "flexible hours", "on-call", "overtime"),
    ),
    (
        QuestionCategory.REMOTE_WORK,
        ("reliable internet", "suitable workspace", "working remotely", "virtual meeting", "asynchronously", "time zone"),
    ),
    (
        QuestionCategory.OFFICE_HYBRID,
        ("work from office", "hybrid work", "five days a week from office", "how far are you from the office"),
    ),
    (QuestionCategory.RELOCATION, ("relocate", "relocation")),
    (
        QuestionCategory.AVAILABILITY,
        ("when can you start", "earliest joining date", "immediately available", "start date",
         "joining date", "available for the entire", "available for an interview", "available for an assessment"),
    ),
    (
        QuestionCategory.STARTUP,
        ("work at a startup", "wearing multiple hats", "rapidly changing requirements", "early-stage environment", "limited resources"),
    ),
    (
        QuestionCategory.PRODUCT_BUSINESS,
        ("product do you admire", "improve our product", "target customer", "business challenge",
         "measure product success", "reduce churn", "launch a new feature", "prioritize features"),
    ),
    (
        QuestionCategory.SITUATIONAL,
        ("what would you do if", "how would you handle a situation"),
    ),
    (
        QuestionCategory.BEHAVIORAL,
        ("tell us about a time", "tell us about a challenging", "tell us about a failure", "tell us about a conflict",
         "tell us about a mistake", "describe a time you"),
    ),
    (
        QuestionCategory.LEADERSHIP,
        ("leadership position", "led a team", "leadership style", "leadership challenge", "motivate teammates", "delegate work"),
    ),
    (
        QuestionCategory.TEAMWORK,
        ("working alone or in a team", "teamwork experience", "disagreements with teammates", "role do you normally play in a team"),
    ),
    (QuestionCategory.STRENGTHS, ("your strength", "greatest strength", "particularly good at", "makes you unique")),
    (QuestionCategory.WEAKNESSES, ("weakness", "trying to improve", "struggle with", "area where you need improvement")),
    (
        QuestionCategory.COMPANY_VALUES,
        ("company value", "demonstrate ownership", "handle ambiguity", "handle failure", "handle pressure",
         "deal with uncertainty", "how do you prioritize", "how do you make decisions", "receive feedback",
         "work environment do you prefer", "what motivates you", "success mean to you"),
    ),
    (
        QuestionCategory.COMPANY_SPECIFIC,
        ("why do you want to work for us", "why do you want to join our company", "why this company",
         "what do you know about our", "attracted you to our company", "our mission", "our competitors",
         "differentiates us", "why should we choose you"),
    ),
    (
        QuestionCategory.MOTIVATION,
        ("why do you want", "why are you interested", "why should we hire", "why this role",
         "why did you apply", "career fit", "why software engineering", "why data science", "why product",
         "excites you about"),
    ),
    (
        QuestionCategory.HIGHER_EDUCATION,
        ("pursue further studies", "pursue an mba", "pursue an ms", "pursue a phd", "study abroad", "gate/gmat/gre"),
    ),
    (
        QuestionCategory.CAREER_GOALS,
        ("see yourself in", "long-term career goal", "short-term goal", "type of career you want",
         "skills do you want to develop", "planning to switch careers", "dream company", "dream job"),
    ),
    (
        QuestionCategory.RESEARCH,
        ("conducted research", "research paper", "research topic", "worked with a professor", "research project"),
    ),
    (
        QuestionCategory.PUBLICATIONS,
        ("publications", "published papers", "technical article", "technical blog", "spoken at conferences"),
    ),
    (
        QuestionCategory.OPEN_SOURCE,
        ("open source", "open-source", "pull request", "repositories do you have", "maintained an open-source"),
    ),
    (
        QuestionCategory.EXTRACURRICULAR,
        ("extracurricular", "hobbies", "outside academics", "participate in sports", "participate in clubs",
         "student organization", "organized college events", "volunteered", "free time"),
    ),
    (
        QuestionCategory.CERTIFICATIONS,
        ("certification", "certificate", "cloud certification"),
    ),
    (
        QuestionCategory.ACHIEVEMENTS,
        ("biggest achievement", "greatest achievement", "won any hackathons", "hackathon",
         "coding competition", "scholarship", "received awards", "organized events"),
    ),
    (
        QuestionCategory.LANGUAGES,
        ("what languages do you speak", "english proficiency", "hindi proficiency", "regional-language",
         "fluent in english", "language certification"),
    ),
    (
        QuestionCategory.APPLICATION_ESSAY,
        ("tell us about yourself", "introduce yourself", "describe your most significant achievement",
         "describe a challenging experience", "describe a failure", "describe a leadership",
         "describe a problem you solved"),
    ),
    (
        QuestionCategory.AI_ML,
        ("machine learning", "deep learning", " nlp", "computer vision", "generative ai", "llm",
         "openai", "gemini api", "claude api", "have you used groq", "have you used ollama", "ai agent",
         "rag system", "vector database", "embedding model", "tool calling", "langchain", "langgraph",
         "hugging face", "fine-tuned", "trained an ml model", "deployed an ai model"),
    ),
    (
        QuestionCategory.CODING_DSA,
        ("dsa proficiency", "algorithm", "data structure", "coding problems", "leetcode rating",
         "codechef rating", "codeforces rating", "hackerrank score", "linked list", "dynamic programming",
         "backtracking", "greedy algorithm"),
    ),
    (
        QuestionCategory.TECHNICAL_SKILLS,
        ("technical skill", "programming language", "rate yourself in", "frontend technolog",
         "backend technolog", "database", "cloud technolog", "devops", "framework", "development tool",
         "version-control", "docker", "kubernetes", "aws/azure/gcp", "ci/cd", "rest api", "graphql",
         "microservices", "which skills", "your skills", "familiar with", "proficient in"),
    ),
    (
        QuestionCategory.PROJECTS,
        ("your project", "significant project", "best project", "project you", "did you deploy it",
         "hardest part", "github repository", "is the project open source"),
    ),
    (
        QuestionCategory.SCHOOL_EDUCATION,
        ("class 10", "class 12", "10th", "12th", "which school", "board did you study", "pcm/pcb", "class 12 stream"),
    ),
    (
        QuestionCategory.ACADEMIC_ELIGIBILITY,
        ("eligible for campus placement", "eligible for this position", "eligibility criteria",
         "final-year student", "graduating in", "academic gap", "gap year", "repeated a year",
         "discontinued any degree", "active backlogs", "cleared all your backlogs"),
    ),
    (
        QuestionCategory.EDUCATION,
        ("university", "college", "institution", "your degree", "your major", "specialization", "branch",
         "field of study", "graduation year", "graduate", "current semester", "current year", "cgpa",
         "cpi", "gpa", "your percentage", "your rank", "currently enrolled", "pursuing a"),
    ),
    (
        QuestionCategory.INTERNSHIP,
        ("internship", "intern", "stipend", "ppo"),
    ),
    (
        QuestionCategory.EXPERIENCE,
        ("work experience", "professional experience", "current company", "current job title",
         "previous company", "previous job title", "your responsibilities", "employment start date",
         "employment end date", "currently employed", "leaving your current company", "employment gap",
         "worked full-time", "worked part-time", "worked remotely", "managed a team", "years of experience"),
    ),
    (
        QuestionCategory.RESUME_DOCUMENTS,
        ("upload your resume", "upload cover letter", "upload transcript", "upload certificate",
         "upload portfolio", "upload additional documents", "provide portfolio url", "provide github url",
         "provide linkedin url"),
    ),
    (
        QuestionCategory.LINKS,
        ("linkedin", "github profile", "portfolio website", "personal website", "kaggle", "leetcode profile",
         "codechef", "hackerrank profile", "social profile"),
    ),
    (
        QuestionCategory.ADDRESS_LOCATION,
        ("current location", "permanent address", "current address", "which city", "your state",
         "your country", "pin code", "zip code", "postal code", "where are you located", "based in"),
    ),
    (
        QuestionCategory.JOB_PREFERENCES,
        ("position are you applying", "department do you prefer", "type of role", "full-time or internship",
         "permanent position", "looking for remote work", "willing to travel", "willing to work internationally"),
    ),
    (
        QuestionCategory.PERSONAL_INFORMATION,
        ("full name", "first name", "middle name", "last name", "preferred name", "email", "phone",
         "mobile number", "date of birth", "your age", "government id", "your name", "contact"),
    ),
]


def _normalize_for_matching(question: str) -> str:
    """Lowercase + collapsed whitespace, kept local to keyword matching.
    The canonical normalize_question (imported above from
    answer_bank_service, also strips punctuation) is what's actually
    exposed on QuestionAnswer.normalized_question and used as the Answer
    Bank lookup key - there's exactly one normalization definition used
    everywhere a candidate-facing "normalized question" is needed;
    punctuation doesn't matter for substring keyword matching here, so
    this local helper skips that extra step purely as a minor optimization."""
    return " ".join(question.strip().lower().split())


def classify_question(question: str) -> QuestionCategory:
    text = _normalize_for_matching(question)
    for category, keywords in _RULES:
        if any(keyword in text for keyword in keywords):
            return category
    if is_knockout_question(question):
        return QuestionCategory.KNOCKOUT
    return QuestionCategory.OTHER
