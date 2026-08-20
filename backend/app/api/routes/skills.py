from app.api.routes.crud_factory import build_crud_router
from app.models.skill import Skill
from app.schemas.skill import SkillCreate, SkillRead, SkillUpdate

router = build_crud_router(
    prefix="/skills",
    tags=["skills"],
    model=Skill,
    create_schema=SkillCreate,
    update_schema=SkillUpdate,
    read_schema=SkillRead,
)
