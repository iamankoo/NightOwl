from app.api.routes.crud_factory import build_crud_router
from app.models.language import Language
from app.schemas.language import LanguageCreate, LanguageRead, LanguageUpdate

router = build_crud_router(
    prefix="/languages",
    tags=["languages"],
    model=Language,
    create_schema=LanguageCreate,
    update_schema=LanguageUpdate,
    read_schema=LanguageRead,
)
