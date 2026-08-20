from app.api.routes.crud_factory import build_crud_router
from app.models.school_education import SchoolEducation
from app.schemas.school_education import (
    SchoolEducationCreate,
    SchoolEducationRead,
    SchoolEducationUpdate,
)

router = build_crud_router(
    prefix="/school-education",
    tags=["school-education"],
    model=SchoolEducation,
    create_schema=SchoolEducationCreate,
    update_schema=SchoolEducationUpdate,
    read_schema=SchoolEducationRead,
)
