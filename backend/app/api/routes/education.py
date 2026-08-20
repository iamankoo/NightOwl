from app.api.routes.crud_factory import build_crud_router
from app.models.education import EducationEntry
from app.schemas.education import EducationCreate, EducationRead, EducationUpdate

router = build_crud_router(
    prefix="/education",
    tags=["education"],
    model=EducationEntry,
    create_schema=EducationCreate,
    update_schema=EducationUpdate,
    read_schema=EducationRead,
)
