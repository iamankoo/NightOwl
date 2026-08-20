"""Locates Next/Back navigation buttons among an already-inspected field
list, for the explicitly-triggered advance_page() action. Multi-page
navigation is deliberately a separate, explicitly-triggered step (not
auto-chained inside fill()) so a human stays in control of pacing and
each page remains independently inspectable.
"""
from app.browser.models import ButtonRole, ElementType, FormField


def find_navigation_button(fields: list[FormField], role: ButtonRole) -> FormField | None:
    candidates = [
        f
        for f in fields
        if f.element_type == ElementType.BUTTON
        and f.button_role == role
        and f.visible
        and f.enabled
    ]
    return candidates[0] if candidates else None
