import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

CURRENT_YEAR = date.today().year


class SchoolEducationBase(BaseModel):
    school: str = Field(min_length=1, max_length=255)
    board: str | None = Field(default=None, max_length=255)
    class_level: str | None = Field(default=None, max_length=50)
    passing_year: int | None = Field(default=None, ge=1950, le=CURRENT_YEAR + 10)
    percentage: float | None = Field(default=None, ge=0, le=100)
    cgpa: float | None = Field(default=None, ge=0, le=10)


class SchoolEducationCreate(SchoolEducationBase):
    pass


class SchoolEducationUpdate(SchoolEducationBase):
    pass


class SchoolEducationRead(SchoolEducationBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
