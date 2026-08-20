"""FastAPI application entrypoint."""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.agents.exceptions import (
    AIOutputValidationError,
    OllamaError,
    OllamaModelNotFoundError,
    OllamaTimeoutError,
    OllamaUnavailableError,
)
from app.api.routes import (
    achievements,
    ai,
    answer_bank,
    browser,
    certifications,
    education,
    experience,
    extracurriculars,
    gmail,
    health,
    jobs,
    languages,
    open_source,
    outreach,
    profile,
    projects,
    research_publications,
    resumes,
    school_education,
    skills,
    whatsapp,
)
from app.browser.exceptions import (
    AuthenticationRequiredError,
    BrowserError,
    CaptchaDetectedError,
    FinalSubmissionBlockedError,
    HumanInterventionRequiredError,
    InvalidURLError,
    SessionNotFoundError,
)
from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(debug=settings.debug)

app = FastAPI(title=settings.app_name, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api")
app.include_router(profile.router, prefix="/api")
app.include_router(resumes.router, prefix="/api")
app.include_router(ai.router, prefix="/api")
app.include_router(education.router, prefix="/api")
app.include_router(experience.router, prefix="/api")
app.include_router(projects.router, prefix="/api")
app.include_router(skills.router, prefix="/api")
app.include_router(certifications.router, prefix="/api")
app.include_router(achievements.router, prefix="/api")
app.include_router(answer_bank.router, prefix="/api")
app.include_router(school_education.router, prefix="/api")
app.include_router(open_source.router, prefix="/api")
app.include_router(research_publications.router, prefix="/api")
app.include_router(extracurriculars.router, prefix="/api")
app.include_router(languages.router, prefix="/api")
app.include_router(browser.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
app.include_router(gmail.router, prefix="/api")
app.include_router(outreach.router, prefix="/api")
app.include_router(whatsapp.router, prefix="/api")


def _error_response(status_code: int, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": str(exc)})


@app.exception_handler(OllamaUnavailableError)
async def ollama_unavailable_handler(request: Request, exc: OllamaUnavailableError):
    return _error_response(503, exc)


@app.exception_handler(OllamaTimeoutError)
async def ollama_timeout_handler(request: Request, exc: OllamaTimeoutError):
    return _error_response(504, exc)


@app.exception_handler(OllamaModelNotFoundError)
async def ollama_model_not_found_handler(request: Request, exc: OllamaModelNotFoundError):
    return _error_response(503, exc)


@app.exception_handler(AIOutputValidationError)
async def ai_output_validation_handler(request: Request, exc: AIOutputValidationError):
    return _error_response(502, exc)


@app.exception_handler(OllamaError)
async def ollama_error_handler(request: Request, exc: OllamaError):
    return _error_response(502, exc)


@app.exception_handler(FinalSubmissionBlockedError)
async def final_submission_blocked_handler(request: Request, exc: FinalSubmissionBlockedError):
    # Structured, explicit body so callers (and the /browser dev page)
    # can tell "blocked on purpose" apart from an ordinary error - this
    # is Phase 5's core safety guarantee, not a failure state.
    return JSONResponse(
        status_code=409,
        content={"status": "FINAL_SUBMISSION_BLOCKED", "detail": str(exc)},
    )


@app.exception_handler(CaptchaDetectedError)
async def captcha_detected_handler(request: Request, exc: CaptchaDetectedError):
    return JSONResponse(status_code=409, content={"status": "CAPTCHA_DETECTED", "detail": str(exc)})


@app.exception_handler(AuthenticationRequiredError)
async def authentication_required_handler(request: Request, exc: AuthenticationRequiredError):
    return JSONResponse(status_code=409, content={"status": "AUTHENTICATION_REQUIRED", "detail": str(exc)})


@app.exception_handler(HumanInterventionRequiredError)
async def human_intervention_required_handler(request: Request, exc: HumanInterventionRequiredError):
    return JSONResponse(
        status_code=409,
        content={
            "status": "human_required",
            "reason": exc.reason,
            "field": exc.field,
            "question": exc.question,
        },
    )


@app.exception_handler(InvalidURLError)
async def invalid_url_handler(request: Request, exc: InvalidURLError):
    return _error_response(400, exc)


@app.exception_handler(SessionNotFoundError)
async def session_not_found_handler(request: Request, exc: SessionNotFoundError):
    return _error_response(404, exc)


@app.exception_handler(BrowserError)
async def browser_error_handler(request: Request, exc: BrowserError):
    return _error_response(502, exc)


@app.get("/")
async def root() -> dict:
    return {"name": settings.app_name, "status": "running"}
