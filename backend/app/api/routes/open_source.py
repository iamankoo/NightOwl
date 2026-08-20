from app.api.routes.crud_factory import build_crud_router
from app.models.open_source import OpenSourceContribution
from app.schemas.open_source import OpenSourceCreate, OpenSourceRead, OpenSourceUpdate

router = build_crud_router(
    prefix="/open-source",
    tags=["open-source"],
    model=OpenSourceContribution,
    create_schema=OpenSourceCreate,
    update_schema=OpenSourceUpdate,
    read_schema=OpenSourceRead,
)
