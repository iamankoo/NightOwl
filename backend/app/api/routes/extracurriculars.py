from app.api.routes.crud_factory import build_crud_router
from app.models.extracurricular import Extracurricular
from app.schemas.extracurricular import (
    ExtracurricularCreate,
    ExtracurricularRead,
    ExtracurricularUpdate,
)

router = build_crud_router(
    prefix="/extracurriculars",
    tags=["extracurriculars"],
    model=Extracurricular,
    create_schema=ExtracurricularCreate,
    update_schema=ExtracurricularUpdate,
    read_schema=ExtracurricularRead,
)
