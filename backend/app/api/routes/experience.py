from app.api.routes.crud_factory import build_crud_router
from app.models.experience import ExperienceEntry
from app.schemas.experience import ExperienceCreate, ExperienceRead, ExperienceUpdate

router = build_crud_router(
    prefix="/experience",
    tags=["experience"],
    model=ExperienceEntry,
    create_schema=ExperienceCreate,
    update_schema=ExperienceUpdate,
    read_schema=ExperienceRead,
)
