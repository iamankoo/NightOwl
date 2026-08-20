from app.api.routes.crud_factory import build_crud_router
from app.models.certification import Certification
from app.schemas.certification import (
    CertificationCreate,
    CertificationRead,
    CertificationUpdate,
)

router = build_crud_router(
    prefix="/certifications",
    tags=["certifications"],
    model=Certification,
    create_schema=CertificationCreate,
    update_schema=CertificationUpdate,
    read_schema=CertificationRead,
)
