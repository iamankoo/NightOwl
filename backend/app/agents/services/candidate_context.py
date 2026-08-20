"""Assembles a compact, factual candidate-context string for LLM prompts.

Built from the structured knowledge base rather than dumping the full
resume text every time - far fewer tokens (faster on CPU-only Ollama),
and every line is traceable to a specific database row rather than
free-form prose the model would have to re-parse. A bounded resume
excerpt is appended too, since a resume may contain relevant detail not
yet entered into the structured knowledge base - but only a fixed-size
excerpt, not the whole document, and only when actually building context
for an LLM call (never for deterministic lookups).
"""
from dataclasses import dataclass, field

from app.models.achievement import Achievement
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

RESUME_EXCERPT_CHARS = 2000


@dataclass
class CandidateContext:
    profile: CandidateProfile
    education: list[EducationEntry] = field(default_factory=list)
    school_education: list[SchoolEducation] = field(default_factory=list)
    experience: list[ExperienceEntry] = field(default_factory=list)
    projects: list[Project] = field(default_factory=list)
    skills: list[Skill] = field(default_factory=list)
    certifications: list[Certification] = field(default_factory=list)
    achievements: list[Achievement] = field(default_factory=list)
    open_source: list[OpenSourceContribution] = field(default_factory=list)
    research_publications: list[ResearchPublication] = field(default_factory=list)
    extracurriculars: list[Extracurricular] = field(default_factory=list)
    languages: list[Language] = field(default_factory=list)
    resume: Resume | None = None

    def has_any_data(self) -> bool:
        """Whether there is enough candidate data to ground an LLM answer
        at all - used to skip a doomed Ollama call entirely."""
        return bool(
            self.profile.first_name
            or self.education
            or self.school_education
            or self.experience
            or self.projects
            or self.skills
            or self.certifications
            or self.achievements
            or self.open_source
            or self.research_publications
            or self.extracurriculars
            or self.languages
            or (self.resume and self.resume.extracted_text)
        )

    def as_prompt_text(self) -> str:
        lines: list[str] = []

        name = " ".join(filter(None, [self.profile.first_name, self.profile.last_name]))
        if name:
            lines.append(f"Name: {name}")
        if self.profile.location:
            lines.append(f"Location: {self.profile.location}")

        for edu in self.education:
            parts = [edu.institution]
            if edu.degree:
                parts.append(edu.degree)
            if edu.specialization:
                parts.append(edu.specialization)
            if edu.graduation_year:
                parts.append(str(edu.graduation_year))
            lines.append("Education: " + ", ".join(parts))

        for school in self.school_education:
            parts = [school.school]
            if school.class_level:
                parts.append(school.class_level)
            if school.passing_year:
                parts.append(str(school.passing_year))
            lines.append("School education: " + ", ".join(parts))

        for exp in self.experience:
            header = f"Experience ({exp.experience_type.value}): {exp.title or 'Role'} at {exp.company}"
            if exp.start_date:
                header += f" ({exp.start_date} - {exp.end_date or 'Present'})"
            lines.append(header)
            if exp.description:
                lines.append(f"  - {exp.description}")

        for proj in self.projects:
            header = f"Project: {proj.name}"
            if proj.technologies:
                header += f" [{', '.join(proj.technologies)}]"
            lines.append(header)
            if proj.description:
                lines.append(f"  - {proj.description}")

        if self.skills:
            lines.append("Skills: " + ", ".join(s.name for s in self.skills))

        if self.certifications:
            lines.append("Certifications: " + ", ".join(c.name for c in self.certifications))

        for ach in self.achievements:
            parts = [ach.title]
            if ach.organization:
                parts.append(ach.organization)
            if ach.metrics:
                parts.append(ach.metrics)
            lines.append("Achievement: " + " - ".join(parts))

        for contrib in self.open_source:
            header = f"Open source: {contrib.project_name}"
            if contrib.contribution:
                header += f" - {contrib.contribution}"
            lines.append(header)

        for pub in self.research_publications:
            header = f"Research/Publication: {pub.title}"
            if pub.publication_type:
                header += f" ({pub.publication_type})"
            lines.append(header)

        for ext in self.extracurriculars:
            header = f"Extracurricular: {ext.role or 'Member'} at {ext.organization}"
            lines.append(header)

        if self.languages:
            lines.append(
                "Languages: "
                + ", ".join(
                    f"{lang.language} ({lang.proficiency})" if lang.proficiency else lang.language
                    for lang in self.languages
                )
            )

        links = [
            f"{label}: {value}"
            for label, value in [
                ("GitHub", self.profile.github),
                ("LinkedIn", self.profile.linkedin),
                ("Portfolio", self.profile.portfolio),
            ]
            if value
        ]
        if links:
            lines.append("Links: " + ", ".join(links))

        if self.resume and self.resume.extracted_text:
            excerpt = self.resume.extracted_text[:RESUME_EXCERPT_CHARS]
            lines.append(f"Resume excerpt:\n{excerpt}")

        return "\n".join(lines) if lines else "No candidate information available."
