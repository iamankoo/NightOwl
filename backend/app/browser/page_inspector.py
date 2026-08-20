"""Extracts structured, form-relevant data from the current page in a
single page.evaluate() JS round-trip (much cheaper than many individual
Playwright locator calls).

Security-critical rule: the extraction script NEVER reads `.value` off a
free-text input/textarea (it could contain sensitive data the user typed
before NightOwl attached, e.g. mid-typed answers). Only structural/
presentational state is captured: tag, type, name, id, label text,
placeholder, aria-label, required/disabled/visibility, and for
checkbox/radio/select only their `checked`/`selected` boolean state
(never arbitrary text).
"""
import logging
from typing import Any

from playwright.async_api import Page

from app.browser.exceptions import PageTimeoutError

logger = logging.getLogger(__name__)

# Tags each extracted element with a data-nightowl-id attribute so a later
# fill() call can locate it reliably even if id/name/aria-label are all
# absent - this is the NTH_OF_TYPE selector fallback's target, not a
# guessed nth-of-type CSS selector (which breaks if sibling elements
# change between inspect and fill).
_EXTRACTION_JS = """
() => {
    const candidates = Array.from(document.querySelectorAll(
        'input, textarea, select, button, a[href], [role="button"], ' +
        '[role="combobox"], [role="listbox"], [aria-haspopup="listbox"], ' +
        '[aria-autocomplete]'
    ));

    // A role="listbox" element that is ONLY the aria-controls target of
    // another trigger (role="combobox" / aria-haspopup="listbox" /
    // aria-autocomplete) is that trigger's options POPUP, not an
    // independent field of its own - without this, an
    // autocomplete/custom-dropdown's (initially empty, often
    // display:none) options container gets misdetected as a second,
    // separate "choice field" with no confident mapping, permanently
    // stuck requiring human review even though the actual trigger field
    // resolved and filled correctly.
    const controlledListboxIds = new Set();
    for (const el of candidates) {
        const role = el.getAttribute('role');
        const ariaHaspopup = el.getAttribute('aria-haspopup');
        const ariaAutocomplete = el.getAttribute('aria-autocomplete');
        const isTrigger = role === 'combobox' || ariaHaspopup === 'listbox' || !!ariaAutocomplete;
        if (isTrigger) {
            const controlsId = el.getAttribute('aria-controls');
            if (controlsId) controlledListboxIds.add(controlsId);
        }
    }
    const relevant = candidates.filter(el => {
        const role = el.getAttribute('role');
        const id = el.getAttribute('id');
        return !(role === 'listbox' && id && controlledListboxIds.has(id));
    });

    function labelFor(el) {
        if (el.id) {
            const byFor = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
            if (byFor && byFor.textContent) return byFor.textContent.trim();
        }
        const wrapping = el.closest('label');
        if (wrapping && wrapping.textContent) return wrapping.textContent.trim();
        const labelledBy = el.getAttribute('aria-labelledby');
        if (labelledBy) {
            const parts = labelledBy.split(/\\s+/)
                .map(id => document.getElementById(id))
                .filter(Boolean)
                .map(n => n.textContent.trim());
            if (parts.length) return parts.join(' ');
        }
        // Fall back to nearby preceding text (common on unassociated-label
        // React/Vue forms): the immediately preceding sibling or parent's
        // preceding sibling text node.
        let prev = el.previousElementSibling;
        if (prev && prev.textContent && prev.textContent.trim().length < 200) {
            return prev.textContent.trim();
        }
        return null;
    }

    function groupQuestion(el) {
        const fieldset = el.closest('fieldset');
        if (fieldset) {
            const legend = fieldset.querySelector('legend');
            if (legend && legend.textContent) return legend.textContent.trim();
        }
        const radiogroup = el.closest('[role="radiogroup"]');
        if (radiogroup) {
            const aria = radiogroup.getAttribute('aria-label');
            if (aria) return aria.trim();
        }
        return null;
    }

    function isVisible(el) {
        const rect = el.getBoundingClientRect();
        const style = window.getComputedStyle(el);
        return (
            rect.width > 0 &&
            rect.height > 0 &&
            style.display !== 'none' &&
            style.visibility !== 'hidden' &&
            el.getAttribute('type') !== 'hidden'
        );
    }

    return relevant.map((el, index) => {
        const nightowlId = `nightowl-el-${index}`;
        el.setAttribute('data-nightowl-id', nightowlId);
        const tag = el.tagName.toLowerCase();
        const role = el.getAttribute('role');
        const ariaHaspopup = el.getAttribute('aria-haspopup');
        const ariaAutocomplete = el.getAttribute('aria-autocomplete');
        // A "combobox-like" trigger: React Select/Radix/MUI Select/an
        // accessible combobox/autocomplete - never a native <select>
        // (handled separately below) and never the popup's own option
        // list. aria-autocomplete alone (no role/aria-haspopup) is a
        // common, valid pattern for plain type-to-search inputs.
        const isComboboxLike = (role === 'combobox' || role === 'listbox' || ariaHaspopup === 'listbox' || !!ariaAutocomplete)
            && role !== 'option';

        let type;
        if (isComboboxLike) {
            // Typeable (has aria-autocomplete, or is an <input>) vs a
            // pure click-to-open trigger - FormDetector maps these two
            // sentinel strings to AUTOCOMPLETE / CUSTOM_DROPDOWN.
            type = (ariaAutocomplete || tag === 'input') ? 'combobox-autocomplete' : 'combobox-dropdown';
        } else {
            type = (el.getAttribute('type') || (tag === 'textarea' ? 'textarea' : tag === 'select' ? 'select' : tag === 'a' ? 'link' : 'text')).toLowerCase();
        }
        const isButtonLike = !isComboboxLike && (tag === 'button' || tag === 'a' || role === 'button' || type === 'submit' || type === 'button');

        let options = [];
        let checked = null;
        if (tag === 'select') {
            options = Array.from(el.options).map(o => o.textContent.trim());
        }
        if (type === 'checkbox' || type === 'radio') {
            checked = !!el.checked;
        }
        if (isComboboxLike) {
            // If the options are already rendered in the DOM (common for
            // accessible listboxes even before "opening"), capture their
            // text now - portal-rendered ones (only present after a
            // click) are picked up later by FormFiller's live interaction.
            const controlsId = el.getAttribute('aria-controls');
            const optionContainer = controlsId ? document.getElementById(controlsId) : null;
            if (optionContainer) {
                options = Array.from(optionContainer.querySelectorAll('[role="option"]'))
                    .map(o => o.textContent.trim())
                    .filter(Boolean);
            }
        }

        let text = null;
        if (tag === 'button' || tag === 'a' || role === 'button' || isComboboxLike) {
            text = (el.textContent || el.value || '').trim();
        }

        return {
            nightowl_id: nightowlId,
            tag,
            type,
            name: el.getAttribute('name'),
            id: el.getAttribute('id'),
            // Buttons/links/comboboxes use their own text (captured below
            // as `text`), never labelFor()'s nearby-text heuristic - that
            // heuristic is for inputs lacking an associated <label>, and
            // would otherwise misattribute an unrelated preceding
            // element's text to a button/dropdown trigger.
            label: (isButtonLike || isComboboxLike) ? null : labelFor(el),
            placeholder: el.getAttribute('placeholder'),
            aria_label: el.getAttribute('aria-label') || (isComboboxLike ? labelFor(el) : null),
            required: el.hasAttribute('required') || el.getAttribute('aria-required') === 'true',
            visible: isVisible(el),
            enabled: !el.disabled && el.getAttribute('aria-disabled') !== 'true',
            options,
            checked,
            text,
            accept: el.getAttribute('accept'),
            href: tag === 'a' ? el.getAttribute('href') : null,
            group_question: (type === 'radio' || type === 'checkbox') ? groupQuestion(el) : null,
            role,
            aria_expanded: el.getAttribute('aria-expanded'),
            aria_controls: el.getAttribute('aria-controls'),
        };
    });
}
"""

_VISIBLE_TEXT_JS = """
() => (document.body ? document.body.innerText : '').slice(0, 4000)
"""


class PageInspector:
    """Stateless - operates on whatever Page it's given."""

    async def extract_elements(self, page: Page) -> list[dict[str, Any]]:
        try:
            raw = await page.evaluate(_EXTRACTION_JS)
        except Exception as exc:
            raise PageTimeoutError(f"Failed to inspect page: {exc}") from exc
        return raw

    async def get_visible_text_excerpt(self, page: Page) -> str:
        try:
            return await page.evaluate(_VISIBLE_TEXT_JS)
        except Exception as exc:
            raise PageTimeoutError(f"Failed to read page text: {exc}") from exc

    async def detect_authentication_page(self, page: Page, text_excerpt: str) -> bool:
        lowered = text_excerpt.lower()
        has_password_field = await page.evaluate(
            "() => !!document.querySelector('input[type=\"password\"]')"
        )
        keyword_hit = any(
            phrase in lowered
            for phrase in ("sign in", "log in", "login", "two-factor", "verification code", "enter otp")
        )
        return bool(has_password_field or keyword_hit)

    async def detect_email_verification_prompt(self, page: Page, text_excerpt: str) -> bool:
        """Recognizes an application page asking the candidate to check
        their email to continue - distinct from detect_authentication_page
        (a site LOGIN page), even though both share a couple of keywords
        ("verification code"). Checked BEFORE the auth check in
        BrowserService._check_for_blockers so the more specific signal
        wins. Phrase list matches the Phase 6C spec exactly; matching is
        substring-based on lowercased text, not exact wording."""
        lowered = text_excerpt.lower()
        phrases = (
            "verify your email",
            "verify your account",
            "confirm your email",
            "email verification",
            "complete your application",
            "one-time password",
            "one time password",
            "verification code",
            "security code",
            "application verification",
        )
        return any(phrase in lowered for phrase in phrases)

    async def detect_captcha(self, page: Page) -> bool:
        try:
            return await page.evaluate(
                """() => {
                    const html = document.documentElement.innerHTML.toLowerCase();
                    return html.includes('recaptcha') || html.includes('hcaptcha')
                        || html.includes('cf-turnstile') || html.includes('are you a robot')
                        || html.includes('captcha');
                }"""
            )
        except Exception:
            return False
