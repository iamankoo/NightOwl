from pydantic import BaseModel


class AIStatus(BaseModel):
    ollama_available: bool
    configured_model: str
    model_available: bool
    available_models: list[str]
