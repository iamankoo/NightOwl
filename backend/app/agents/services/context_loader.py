"""Loads a CandidateContext from the database. Kept separate from
CandidateContext itself so the dataclass has no DB dependency."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.services.candidate_context import CandidateContext
from app.db.repositories.generic import CRUDRepository
from app.models.achievement import Achievement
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
from app.services import profile_service


async def load_candidate_context(
    db: AsyncSession, resume: Resume | None
) -> CandidateContext:
    profile = await profile_service.get_or_create_profile(db)
    education = await CRUDRepository(EducationEntry).list_all(db)
    school_education = await CRUDRepository(SchoolEducation).list_all(db)
    experience = await CRUDRepository(ExperienceEntry).list_all(db)
    projects = await CRUDRepository(Project).list_all(db)
    skills = await CRUDRepository(Skill).list_all(db)
    certifications = await CRUDRepository(Certification).list_all(db)
    achievements = await CRUDRepository(Achievement).list_all(db)
    open_source = await CRUDRepository(OpenSourceContribution).list_all(db)
    research_publications = await CRUDRepository(ResearchPublication).list_all(db)
    extracurriculars = await CRUDRepository(Extracurricular).list_all(db)
    languages = await CRUDRepository(Language).list_all(db)
    return CandidateContext(
        profile=profile,
        education=education,
        school_education=school_education,
        experience=experience,
        projects=projects,
        skills=skills,
        certifications=certifications,
        achievements=achievements,
        open_source=open_source,
        research_publications=research_publications,
        extracurriculars=extracurriculars,
        languages=languages,
        resume=resume,
    )
