from app.api.routes.crud_factory import build_crud_router
from app.models.project import Project
from app.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate

router = build_crud_router(
    prefix="/projects",
    tags=["projects"],
    model=Project,
    create_schema=ProjectCreate,
    update_schema=ProjectUpdate,
    read_schema=ProjectRead,
)
