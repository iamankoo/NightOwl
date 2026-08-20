import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.deps import get_storage
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.achievement import Achievement
from app.models.answer_bank import AnswerBankEntry
from app.models.candidate_profile import CandidateProfile
from app.models.certification import Certification
from app.models.education import EducationEntry
from app.models.experience import ExperienceEntry
from app.models.extracurricular import Extracurricular
from app.models.language import Language
from app.models.open_source import OpenSourceContribution
from app.models.project import Project
from app.models.research_publication import ResearchPublication
from app.models.resume import Resume
from app.models.school_education import SchoolEducation
from app.models.skill import Skill
from app.services.storage import LocalStorageBackend

# Every repeatable Candidate Knowledge Base entity (plus the profile
# singleton and the resume library) that a real, permanently-committed
# candidate row can exist in within the shared dev database - see the
# db_session docstring below for why these are cleared inside each test's
# own (rolled-back) savepoint rather than actually deleted.
_ISOLATED_MODELS = [
    CandidateProfile,
    EducationEntry,
    SchoolEducation,
    ExperienceEntry,
    Project,
    Skill,
    Certification,
    Achievement,
    OpenSourceContribution,
    ResearchPublication,
    Extracurricular,
    Language,
    AnswerBankEntry,
    Resume,
]


@pytest_asyncio.fixture
async def _engine():
    """Real MySQL engine, per the project rule that DB-backed tests must
    run against an actual database rather than faking success. If MySQL
    isn't reachable, this fixture - and everything that depends on it -
    fails loudly instead of skipping silently.

    Function-scoped (not session-scoped) deliberately: pytest-asyncio
    gives each test function its own event loop by default, and an
    asyncmy connection pool created in one loop breaks if reused from
    another, so the engine must be created fresh per test.
    """
    engine = create_async_engine(get_settings().database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(_engine):
    """Each test runs inside its own transaction (with a SAVEPOINT so the
    application code's own commit() calls don't escape it), which is
    rolled back afterward so tests never leave data behind in the shared
    development database.

    As of Phase 7A.1-7A.3, the shared dev database holds the user's real,
    permanently committed Candidate Knowledge Base (profile, education,
    experience, projects, skills, certifications, achievements, languages,
    resumes, ...) - CandidateProfile is a genuine singleton
    (get_first_profile() does a bare `LIMIT 1` with no ORDER BY - see
    app/db/repositories/profile_repository.py), and every other entity in
    _ISOLATED_MODELS is listed with no filter by every CRUD-lifecycle/
    resume-matching test (list_all()/list_resumes() have no WHERE clause).
    A test that lists or creates against any of these would otherwise
    silently see (or race against) real candidate data instead of the
    empty-then-self-created state it expects.

    Deleting each model here happens INSIDE this test's own savepoint, so
    it's rolled back afterward and the real rows are never actually
    touched - it only keeps every test's assertions isolated to whatever
    that test creates itself, regardless of what real candidate data now
    exists in the shared dev database.
    """
    async with _engine.connect() as connection:
        await connection.begin()
        session = AsyncSession(bind=connection, join_transaction_mode="create_savepoint")
        for model in _ISOLATED_MODELS:
            await session.execute(delete(model))
        yield session
        await session.close()
        await connection.rollback()


@pytest.fixture
def storage(tmp_path):
    return LocalStorageBackend(str(tmp_path / "resumes"))


@pytest_asyncio.fixture
async def client(db_session, storage):
    async def _get_db_override():
        yield db_session

    def _get_storage_override():
        return storage

    app.dependency_overrides[get_db] = _get_db_override
    app.dependency_overrides[get_storage] = _get_storage_override

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()
