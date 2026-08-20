"""Application configuration, loaded from environment variables / .env.

All configuration must come from the environment. Never hardcode secrets
or connection strings in source code.
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolved relative to this file (backend/app/core/config.py -> backend/)
# rather than left as a bare ".env", so the right file is found regardless
# of the process's current working directory when uvicorn/pytest/alembic
# are launched.
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # General
    app_name: str = "NightOwl"
    environment: str = "development"
    debug: bool = True

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: list[str] = ["http://localhost:3000"]

    # Database (MySQL via the asyncmy driver)
    database_url: str = "mysql+asyncmy://nightowl:nightowl@localhost:3306/nightowl"

    # Ollama - local LLM runtime only; never a paid cloud provider. The
    # model is never hardcoded elsewhere - every AI service reads it from
    # here (which reads it from the environment).
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    # Generous default: measured ~355s for a single *minimal* (12-word)
    # structured job-analysis call on this reference machine's CPU-only
    # Ollama setup (no GPU - size_vram: 0) with qwen2.5:7b. A real,
    # full-length job description will take longer still, so 300s was not
    # safe as a default; GPU users can lower this in .env.
    ollama_timeout_seconds: float = 600.0

    # Resume-match scoring weights (must sum to 1.0; the scorer normalizes
    # defensively if they don't). See app/agents/services/scoring.py for
    # the formula these feed into.
    weight_required_skills: float = 0.40
    weight_preferred_skills: float = 0.15
    weight_experience: float = 0.20
    weight_education: float = 0.10
    weight_role_relevance: float = 0.15

    # Resume storage (local filesystem, outside the frontend's public dir)
    resume_storage_dir: str = "./storage/resumes"
    max_resume_size_mb: int = 10

    # Playwright browser automation - a dedicated, isolated browser
    # process, never the user's normal Chrome/Edge (see app/browser/).
    playwright_headless: bool = True
    playwright_browser: str = "chromium"  # chromium | firefox | webkit
    playwright_timeout_ms: int = 30_000
    playwright_navigation_timeout_ms: int = 45_000
    # Safe mode forbids clicking anything classified as a final
    # submission action, regardless of any other setting - Phase 5 must
    # never submit a real application. There is deliberately no
    # documented way to turn this off in this phase.
    playwright_safe_mode: bool = True
    # Phase 5.5: whether NightOwl may click a positively-identified final
    # submission button at all. False (default) preserves Phase 5's
    # behavior exactly (FINAL_SUBMISSION_BLOCKED, human clicks manually).
    # True only permits a click after BrowserService's full pre-submission
    # checklist passes (see browser_service._run_pre_submission_checks) -
    # it never bypasses that checklist or the FormFiller-level independent
    # final-submission re-verification.
    auto_submit: bool = False
    # Phase 7D: the minimum JobMatchResult.recommendation tier
    # (app/agents/schemas/job_match.py) JobProcessor requires before it
    # will proceed past resume selection/filling for a job automatically.
    # "human_review" is never an eligible value here - a HUMAN_REVIEW
    # recommendation always pauses regardless of this setting (see
    # app/jobs/processor.py::_decide_application). Ordered tiers:
    # not_recommended < weak_match < good_match < strong_match.
    auto_apply_minimum_recommendation: str = "good_match"
    # Phase 7D introduced this gated behind an opt-in default (False),
    # purely because of a test-isolation risk discovered at the time (an
    # existing API test queuing a real company name would otherwise
    # trigger live discovery network/browser activity mid-test-suite).
    # CompanyDiscoveryService itself already has real, independent safety
    # verification built in (Phase 6B: domain-confidence scoring,
    # registrable-domain checks, an ATS allowlist, robots.txt compliance,
    # strictly-sequential rate-limited requests) - there is no
    # architectural reason company discovery is less safe to run
    # automatically than any other step already in this pipeline (JD
    # extraction, resume matching, form filling all already run
    # unattended). Phase 7E enables it by default and instead fixes the
    # test-isolation gap directly (see tests/jobs/test_jobs_api.py's
    # company-discovery test, which now explicitly overrides the
    # discovery service dependency with a fake rather than relying on
    # this setting being off).
    auto_discover_company_careers: bool = True
    # Exact-text (case/whitespace-normalized) allow-list of consent/legal
    # declarations the candidate has explicitly pre-approved - empty by
    # default, so every consent/legal checkbox requires human review
    # until the user opts a specific declaration in. See
    # app/browser/field_mapper.py::_map_checkbox.
    allowed_consent_declarations: list[str] = []

    # Contextual-question AI provider (see app/agents/providers/). Ollama
    # is kept fully available as an optional fallback/development
    # provider, but is no longer the default - see chatgpt_browser_*
    # settings below. This only affects QuestionAnswerer's contextual
    # (step 6) generation; JobAnalyzer/ResumeMatcher/CoverLetterGenerator
    # are unaffected and always use Ollama directly.
    ai_provider: str = "chatgpt_browser"  # chatgpt_browser | ollama

    # ChatGPT browser provider - drives NightOwl's own dedicated,
    # PERSISTENT Chromium profile at chatgpt.com. No OpenAI API key is
    # used. The profile directory is where a manual ChatGPT login is
    # stored (via launch_persistent_context) so it survives restarts;
    # NightOwl never automates that login. Headless defaults to false
    # here (unlike PLAYWRIGHT_HEADLESS above) because the first login
    # must happen in a visible window - set true once already signed in.
    chatgpt_browser_profile_dir: str = "./storage/chatgpt_browser_profile"
    chatgpt_browser_headless: bool = False
    chatgpt_navigation_timeout_ms: int = 30_000
    chatgpt_response_timeout_ms: int = 120_000

    # Phase 6B: company/career discovery (app/discovery/). Read-only,
    # deterministic-first discovery of a company's official site and
    # careers page from a bare company name - never an application
    # submission path. See app/discovery/company_discovery_service.py.
    company_discovery_cache_ttl_hours: int = 168  # 1 week
    company_discovery_max_domain_candidates: int = 5
    company_discovery_max_jobs: int = 20
    # A candidate must clear this confidence to be treated as the
    # verified official domain without human review.
    company_discovery_min_confidence: float = 0.7
    # If the top two candidates are within this margin of each other,
    # identity is ambiguous even if the top one clears min_confidence.
    company_discovery_ambiguous_margin: float = 0.15
    # Politeness delay between discovery page navigations (seconds).
    company_discovery_navigation_delay_seconds: float = 0.5

    # Phase 6C: Gmail integration (app/gmail/) - READ-ONLY application
    # verification-email reading. Disabled by default; no client
    # secret/token is ever hardcoded here. See README.md's "Gmail
    # integration" section.
    gmail_enabled: bool = False
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_redirect_uri: str = "http://localhost:8000/api/gmail/oauth/callback"
    # Narrowest practical scope for this phase - read-only, no send/
    # delete/modify. See README's "Minimum scopes" note.
    gmail_scopes: list[str] = ["https://www.googleapis.com/auth/gmail.readonly"]
    # Base64 urlsafe 32-byte Fernet key used to encrypt stored OAuth
    # tokens at rest (see app/core/crypto.py). Generate one with:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Left unset by default - connecting Gmail without a key configured
    # fails loudly rather than silently storing tokens unencrypted.
    gmail_token_encryption_key: str | None = None
    # Dedicated, isolated, PERSISTENT Chromium profile the user manually
    # signs in to Google with - never the user's normal browser, and
    # NightOwl never automates the login/MFA/CAPTCHA itself. Mirrors
    # chatgpt_browser_profile_dir's design exactly.
    gmail_browser_profile_dir: str = "./storage/gmail_browser_profile"
    gmail_browser_headless: bool = False
    # Bounded polling for an in-flight verification-email wait - see
    # app/gmail/application_verification_service.py. Conservative
    # defaults; never polls indefinitely.
    gmail_poll_interval_seconds: float = 5.0
    gmail_max_wait_seconds: float = 120.0
    # An OTP/verification email older than this is never treated as
    # current - see app/gmail/relevance.py.
    gmail_max_message_age_minutes: int = 30

    # Phase 6E: WhatsApp application-submitted notifications
    # (app/whatsapp/). Off by default. Talks to a separate local Node.js
    # process (whatsapp-service/, Baileys-based) over HTTP - never embeds
    # a Node runtime in this FastAPI process. See README's "WhatsApp
    # notifications" section.
    whatsapp_enabled: bool = False
    # The ONLY recipient NightOwl will ever WhatsApp - never overridable
    # per-application, never taken from job/company/recruiter data. See
    # app/whatsapp/notification_service.py.
    whatsapp_notification_number: str = ""
    # Used only when a configured number has no explicit country code
    # (a bare 10-digit local number) - never used to guess an arbitrary
    # recipient's country, only this one configured number.
    whatsapp_default_country_code: str = "91"
    # The local whatsapp-service's base URL - 127.0.0.1 only by
    # convention/default, never meant to be reachable over the network.
    whatsapp_service_url: str = "http://127.0.0.1:3100"
    # Optional shared secret sent as the x-nightowl-token header - must
    # match whatsapp-service's WHATSAPP_SERVICE_TOKEN if either is set.
    whatsapp_service_token: str = ""
    # Whether a confirmed application submission automatically triggers a
    # notification - independent of whatsapp_enabled so the toggle can be
    # switched off without disconnecting WhatsApp entirely.
    whatsapp_auto_notify: bool = True
    whatsapp_reconnect_enabled: bool = True
    whatsapp_reconnect_delay_seconds: float = 5.0
    whatsapp_max_reconnect_attempts: int = 5

    # Phase 6D: cold email / recruiter outreach (app/outreach/). The
    # Phase 6C `gmail_scopes` connection stays read-only by default;
    # sending requires this SEPARATE, explicitly-granted scope via
    # GmailConnectionService.start_send_authorization - never silently
    # added to the read-only connection. See README's "Gmail send
    # permission" section.
    gmail_send_scopes: list[str] = ["https://www.googleapis.com/auth/gmail.send"]
    # Master kill switch for actually sending outreach email (Phase 6D
    # spec section 15: "EMAIL_SEND_ENABLED=false" by default). Even with
    # Gmail connected and send-authorized, POST /api/outreach/send refuses
    # to send while this is false - drafting/preview/approval still work.
    email_send_enabled: bool = False
    # Default word-count guidance for AI-personalized outreach content
    # (Phase 6D spec section 28: "~100-200 words", configurable).
    outreach_target_word_count: int = 180


@lru_cache
def get_settings() -> Settings:
    return Settings()
