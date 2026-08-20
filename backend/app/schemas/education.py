import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

CURRENT_YEAR = date.today().year


class EducationBase(BaseModel):
    institution: str = Field(min_length=1, max_length=255)
    degree: str | None = Field(default=None, max_length=255)
    specialization: str | None = Field(default=None, max_length=255)
    start_year: int | None = Field(default=None, ge=1950, le=CURRENT_YEAR + 10)
    graduation_year: int | None = Field(default=None, ge=1950, le=CURRENT_YEAR + 10)
    # cgpa/gpa/percentage are independent fields, not interchangeable -
    # only populate the one that matches the candidate's actual grading
    # system; never convert between scales.
    cgpa: float | None = Field(default=None, ge=0, le=10)
    gpa: float | None = Field(default=None, ge=0, le=10)
    percentage: float | None = Field(default=None, ge=0, le=100)
    achievements: str | None = None
    coursework: str | None = None
    description: str | None = Field(default=None, max_length=2000)


class EducationCreate(EducationBase):
    pass


class EducationUpdate(EducationBase):
    pass


class EducationRead(EducationBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
