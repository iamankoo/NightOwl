from app.api.routes.crud_factory import build_crud_router
from app.models.research_publication import ResearchPublication
from app.schemas.research_publication import (
    ResearchPublicationCreate,
    ResearchPublicationRead,
    ResearchPublicationUpdate,
)

router = build_crud_router(
    prefix="/research-publications",
    tags=["research-publications"],
    model=ResearchPublication,
    create_schema=ResearchPublicationCreate,
    update_schema=ResearchPublicationUpdate,
    read_schema=ResearchPublicationRead,
)
