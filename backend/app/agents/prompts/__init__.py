"""Prompt templates, loaded from .txt files rather than embedded in code
so they can be reviewed/edited independently of the services that use
them. Uses string.Template ($placeholder) rather than str.format, since
prompts may contain literal curly braces (JSON examples) that would
collide with .format()'s syntax.
"""
from pathlib import Path
from string import Template

PROMPTS_DIR = Path(__file__).resolve().parent


def render_prompt(name: str, **variables: str) -> str:
    template_path = PROMPTS_DIR / f"{name}.txt"
    template = Template(template_path.read_text(encoding="utf-8"))
    return template.substitute(**variables)
