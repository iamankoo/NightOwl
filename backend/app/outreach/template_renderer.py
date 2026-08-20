"""Pure data-substitution template engine for {{namespace.field}}
placeholders. Deliberately NOT string.Template/str.format/Jinja2 - this
must never evaluate template content as code (see the Phase 6D spec's
"Template rendering must be data substitution only" / "Do not support
arbitrary code execution inside templates"). A placeholder is replaced
verbatim with its resolved string value, or left untouched and reported
back in `unresolved` if the variable name isn't in the supplied context.
"""
import re
from dataclasses import dataclass

_VARIABLE_PATTERN = re.compile(r"\{\{\s*([a-zA-Z][a-zA-Z0-9_]*\.[a-zA-Z][a-zA-Z0-9_]*)\s*\}\}")


@dataclass
class RenderResult:
    text: str
    unresolved_variables: list[str]


def render(template_text: str, variables: dict[str, str]) -> RenderResult:
    unresolved: list[str] = []

    def _substitute(match: re.Match) -> str:
        key = match.group(1)
        if key not in variables or variables[key] is None:
            if key not in unresolved:
                unresolved.append(key)
            return match.group(0)
        return str(variables[key])

    rendered = _VARIABLE_PATTERN.sub(_substitute, template_text)
    return RenderResult(text=rendered, unresolved_variables=unresolved)


def extract_variables(template_text: str) -> list[str]:
    """Every {{namespace.field}} placeholder referenced in a template -
    used by the template editor's live variable list, never for
    rendering."""
    seen: list[str] = []
    for match in _VARIABLE_PATTERN.finditer(template_text):
        key = match.group(1)
        if key not in seen:
            seen.append(key)
    return seen
