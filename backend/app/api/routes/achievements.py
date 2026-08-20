from app.api.routes.crud_factory import build_crud_router
from app.models.achievement import Achievement
from app.schemas.achievement import (
    AchievementCreate,
    AchievementRead,
    AchievementUpdate,
)

router = build_crud_router(
    prefix="/achievements",
    tags=["achievements"],
    model=Achievement,
    create_schema=AchievementCreate,
    update_schema=AchievementUpdate,
    read_schema=AchievementRead,
)
