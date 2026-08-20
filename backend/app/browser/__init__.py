"""Playwright browser automation engine (Phase 5).

Isolated browser automation for inspecting and safely filling job
application forms. Never submits a real application - any button
classified as a final-submission action is detected and blocked, never
clicked. See form_filler.py and exceptions.FinalSubmissionBlockedError.
"""
