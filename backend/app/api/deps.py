"""Shared FastAPI dependencies."""
from functools import lru_cache

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.clients.ollama_client import OllamaClient
from app.agents.providers.base import ContextualAnswerProvider
from app.agents.providers.chatgpt_browser_provider import ChatGPTBrowserProvider
from app.agents.providers.chatgpt_session import ChatGPTBrowserSession
from app.agents.providers.ollama_provider import OllamaAnswerProvider
from app.agents.services.candidate_context_service import CandidateContextService
from app.agents.services.cover_letter_generator import CoverLetterGenerator
from app.agents.services.job_matching_service import JobMatchingService
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.question_answerer import QuestionAnswerer
from app.agents.services.resume_matcher import ResumeMatcher
from app.agents.services.scoring import ScoringWeights
from app.browser.browser_service import BrowserService, SessionStore
from app.browser.field_mapper import FieldMapper
from app.browser.form_detector import FormDetector
from app.browser.form_filler import FormFiller
from app.browser.manager import BrowserManager
from app.browser.page_inspector import PageInspector
from app.core.config import get_settings
from app.core.crypto import TokenCipher
from app.db.session import get_db
from app.discovery.company_discovery_service import CompanyDiscoveryService
from app.discovery.http_probe import HttpProbe
from app.discovery.search_provider import (
    CompanySearchProvider,
    HeuristicDomainSearchProvider,
)
from app.gmail.application_verification_service import (
    ApplicationEmailVerificationService,
)
from app.gmail.connection_service import GmailConnectionService
from app.gmail.google_provider import GoogleGmailProvider
from app.gmail.oauth_client import GoogleOAuthClient
from app.gmail.provider import GmailProvider
from app.jobs.job_extractor import JobDescriptionExtractor
from app.jobs.processor import JobProcessor
from app.outreach.availability_message import AvailabilityMessageGenerator
from app.outreach.availability_service import CandidateAvailabilityService
from app.outreach.composer import OutreachComposer
from app.outreach.personalizer import OutreachPersonalizer
from app.outreach.send_service import OutreachSendService
from app.outreach.template_selector import OutreachTemplateSelector
from app.services.storage import LocalStorageBackend, StorageBackend
from app.whatsapp.connection_service import WhatsAppConnectionService
from app.whatsapp.local_service_provider import LocalWhatsAppServiceProvider
from app.whatsapp.notification_service import WhatsAppNotificationService
from app.whatsapp.provider import WhatsAppProvider


@lru_cache
def _storage_backend() -> LocalStorageBackend:
    settings = get_settings()
    return LocalStorageBackend(settings.resume_storage_dir)


def get_storage() -> StorageBackend:
    return _storage_backend()


@lru_cache
def get_ollama_client() -> OllamaClient:
    settings = get_settings()
    return OllamaClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout=settings.ollama_timeout_seconds,
    )


def get_job_analyzer(
    client: OllamaClient = Depends(get_ollama_client),
) -> JobAnalyzer:
    # client is a Depends() parameter (not a direct get_ollama_client()
    # call) specifically so app.dependency_overrides[get_ollama_client]
    # propagates through this dependency in tests - FastAPI only resolves
    # overrides for dependencies expressed via Depends().
    return JobAnalyzer(client)


def get_scoring_weights() -> ScoringWeights:
    settings = get_settings()
    return ScoringWeights(
        required_skills=settings.weight_required_skills,
        preferred_skills=settings.weight_preferred_skills,
        experience=settings.weight_experience,
        education=settings.weight_education,
        role_relevance=settings.weight_role_relevance,
    )


def get_resume_matcher(
    client: OllamaClient = Depends(get_ollama_client),
    weights: ScoringWeights = Depends(get_scoring_weights),
) -> ResumeMatcher:
    return ResumeMatcher(client, weights)


@lru_cache
def get_chatgpt_browser_session() -> ChatGPTBrowserSession:
    # Owns the single, dedicated, PERSISTENT Playwright context for
    # chatgpt.com - must be a singleton (not recreated per request) so a
    # manual login and the underlying browser process both persist across
    # requests, same reasoning as get_browser_manager() above.
    return ChatGPTBrowserSession(get_settings())


def get_answer_provider(
    client: OllamaClient = Depends(get_ollama_client),
    chatgpt_session: ChatGPTBrowserSession = Depends(get_chatgpt_browser_session),
) -> ContextualAnswerProvider:
    # Both candidate dependencies are declared via Depends() (not called
    # directly) so app.dependency_overrides[get_ollama_client] still
    # reaches the ollama path in tests regardless of which provider
    # AI_PROVIDER selects.
    settings = get_settings()
    if settings.ai_provider == "ollama":
        return OllamaAnswerProvider(client)
    return ChatGPTBrowserProvider(chatgpt_session)


@lru_cache
def get_candidate_context_service() -> CandidateContextService:
    return CandidateContextService()


def get_question_answerer(
    provider: ContextualAnswerProvider = Depends(get_answer_provider),
    analyzer: JobAnalyzer = Depends(get_job_analyzer),
    context_service: CandidateContextService = Depends(get_candidate_context_service),
) -> QuestionAnswerer:
    return QuestionAnswerer(provider, analyzer, context_service)


def get_cover_letter_generator(
    client: OllamaClient = Depends(get_ollama_client),
    analyzer: JobAnalyzer = Depends(get_job_analyzer),
) -> CoverLetterGenerator:
    return CoverLetterGenerator(client, analyzer)


@lru_cache
def get_browser_manager() -> BrowserManager:
    # Owns the single, isolated Playwright driver + browser process for
    # the whole app - must be a singleton, never recreated per request.
    return BrowserManager(get_settings())


@lru_cache
def get_page_inspector() -> PageInspector:
    return PageInspector()


@lru_cache
def get_form_detector() -> FormDetector:
    return FormDetector()


def get_field_mapper(
    question_answerer: QuestionAnswerer = Depends(get_question_answerer),
) -> FieldMapper:
    # question_answerer is a Depends() parameter (not a direct call) so
    # app.dependency_overrides[get_ollama_client] still reaches it in
    # tests, same as every other agents/* dependency above.
    settings = get_settings()
    return FieldMapper(question_answerer, allowed_consent_declarations=settings.allowed_consent_declarations)


@lru_cache
def get_form_filler() -> FormFiller:
    return FormFiller()


@lru_cache
def get_session_store() -> SessionStore:
    # Session state must survive across separate HTTP requests (open,
    # then later inspect/fill/close) - kept as its own singleton so
    # BrowserService itself can stay a cheap, per-request Depends() chain.
    return SessionStore()


def get_browser_service(
    manager: BrowserManager = Depends(get_browser_manager),
    inspector: PageInspector = Depends(get_page_inspector),
    detector: FormDetector = Depends(get_form_detector),
    mapper: FieldMapper = Depends(get_field_mapper),
    filler: FormFiller = Depends(get_form_filler),
    store: SessionStore = Depends(get_session_store),
) -> BrowserService:
    return BrowserService(manager, inspector, detector, mapper, filler, store, get_settings())


@lru_cache
def get_job_description_extractor() -> JobDescriptionExtractor:
    return JobDescriptionExtractor()


@lru_cache
def get_token_cipher() -> TokenCipher:
    return TokenCipher(get_settings())


@lru_cache
def get_google_oauth_client() -> GoogleOAuthClient:
    return GoogleOAuthClient(get_settings())


def get_gmail_connection_service(
    oauth_client: GoogleOAuthClient = Depends(get_google_oauth_client),
    browser_manager: BrowserManager = Depends(get_browser_manager),
    cipher: TokenCipher = Depends(get_token_cipher),
) -> GmailConnectionService:
    return GmailConnectionService(get_settings(), oauth_client, browser_manager, cipher)


def get_gmail_provider(
    db: AsyncSession = Depends(get_db),
    connection_service: GmailConnectionService = Depends(get_gmail_connection_service),
) -> GmailProvider:
    # A closure bound to THIS request's db session - GoogleGmailProvider
    # itself has no knowledge of OAuth/token storage (see its docstring);
    # it only ever asks for "a currently-valid access token" each time it
    # calls the Gmail API, and GmailConnectionService handles refreshing
    # transparently.
    async def _access_token_provider() -> str:
        return await connection_service.get_valid_access_token(db)

    return GoogleGmailProvider(_access_token_provider)


def get_application_email_verification_service(
    provider: GmailProvider = Depends(get_gmail_provider),
) -> ApplicationEmailVerificationService:
    return ApplicationEmailVerificationService(provider, get_settings())


@lru_cache
def get_whatsapp_provider() -> WhatsAppProvider:
    settings = get_settings()
    return LocalWhatsAppServiceProvider(settings.whatsapp_service_url, settings.whatsapp_service_token)


def get_whatsapp_connection_service(
    provider: WhatsAppProvider = Depends(get_whatsapp_provider),
) -> WhatsAppConnectionService:
    return WhatsAppConnectionService(provider, get_settings())


def get_whatsapp_notification_service(
    provider: WhatsAppProvider = Depends(get_whatsapp_provider),
) -> WhatsAppNotificationService:
    return WhatsAppNotificationService(provider, get_settings())


@lru_cache
def get_company_search_provider() -> CompanySearchProvider:
    # The default, no-external-search-API implementation (see
    # app/discovery/search_provider.py) - swappable for a real
    # search-API-backed provider later without touching
    # CompanyDiscoveryService, which only depends on this interface.
    return HeuristicDomainSearchProvider()


@lru_cache
def get_http_probe() -> HttpProbe:
    return HttpProbe()


def get_company_discovery_service(
    browser_service: BrowserService = Depends(get_browser_service),
    search_provider: CompanySearchProvider = Depends(get_company_search_provider),
    http_probe: HttpProbe = Depends(get_http_probe),
) -> CompanyDiscoveryService:
    return CompanyDiscoveryService(browser_service, search_provider, get_settings(), http_probe)


# --- Phase 6D: cold email / recruiter outreach --------------------------


@lru_cache
def get_availability_service() -> CandidateAvailabilityService:
    return CandidateAvailabilityService()


def get_job_matching_service(
    resume_matcher: ResumeMatcher = Depends(get_resume_matcher),
    context_service: CandidateContextService = Depends(get_candidate_context_service),
    availability_service: CandidateAvailabilityService = Depends(get_availability_service),
) -> JobMatchingService:
    return JobMatchingService(resume_matcher, context_service, availability_service)


def get_job_processor(
    browser_service: BrowserService = Depends(get_browser_service),
    job_analyzer: JobAnalyzer = Depends(get_job_analyzer),
    resume_matcher: ResumeMatcher = Depends(get_resume_matcher),
    extractor: JobDescriptionExtractor = Depends(get_job_description_extractor),
    storage: StorageBackend = Depends(get_storage),
    email_verification_service: ApplicationEmailVerificationService = Depends(
        get_application_email_verification_service
    ),
    whatsapp_notification_service: WhatsAppNotificationService = Depends(get_whatsapp_notification_service),
    matching_service: JobMatchingService = Depends(get_job_matching_service),
    context_service: CandidateContextService = Depends(get_candidate_context_service),
    company_discovery_service: CompanyDiscoveryService = Depends(get_company_discovery_service),
) -> JobProcessor:
    # Phase 7D: matching_service/context_service are supplied here (the
    # real, production DI path used by /api/jobs/queue/process-next), so
    # the application-decision gate is ACTIVE for actual job processing -
    # see JobProcessor._decide_application. Tests that construct
    # JobProcessor directly without these arguments keep the exact
    # pre-Phase-7D pipeline (a no-op when None).
    #
    # company_discovery_service is passed only when
    # settings.auto_discover_company_careers is explicitly enabled - real
    # discovery is real network/browser activity (Phase 6B), which must
    # never fire automatically inside process-next unless the user opted
    # in (see _handle_company_item and the setting's own docstring).
    settings = get_settings()
    return JobProcessor(
        browser_service,
        job_analyzer,
        resume_matcher,
        extractor,
        storage,
        settings,
        email_verification_service=email_verification_service,
        whatsapp_notification_service=whatsapp_notification_service,
        matching_service=matching_service,
        context_service=context_service,
        company_discovery_service=company_discovery_service if settings.auto_discover_company_careers else None,
    )


@lru_cache
def get_availability_message_generator() -> AvailabilityMessageGenerator:
    return AvailabilityMessageGenerator()


@lru_cache
def get_outreach_template_selector() -> OutreachTemplateSelector:
    return OutreachTemplateSelector()


def get_outreach_personalizer(
    provider: ContextualAnswerProvider = Depends(get_answer_provider),
) -> OutreachPersonalizer:
    # provider is a Depends() parameter (not a direct call) for the same
    # dependency-override reason as every other agents/* dependency above.
    return OutreachPersonalizer(provider)


def get_outreach_composer(
    availability_service: CandidateAvailabilityService = Depends(get_availability_service),
    message_generator: AvailabilityMessageGenerator = Depends(get_availability_message_generator),
    selector: OutreachTemplateSelector = Depends(get_outreach_template_selector),
    job_analyzer: JobAnalyzer = Depends(get_job_analyzer),
    resume_matcher: ResumeMatcher = Depends(get_resume_matcher),
    personalizer: OutreachPersonalizer = Depends(get_outreach_personalizer),
) -> OutreachComposer:
    return OutreachComposer(
        availability_service, message_generator, selector, job_analyzer, resume_matcher, personalizer
    )


def get_outreach_send_service(
    gmail_provider: GmailProvider = Depends(get_gmail_provider),
    connection_service: GmailConnectionService = Depends(get_gmail_connection_service),
    storage: StorageBackend = Depends(get_storage),
) -> OutreachSendService:
    return OutreachSendService(get_settings(), gmail_provider, connection_service, storage)
