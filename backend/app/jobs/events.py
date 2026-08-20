"""Structured processing events (section 35 of the Phase 6A spec) - each
stage of JobProcessor's pipeline emits one, logged at INFO so they're
visible in normal logs and available for the dashboard/history without
a separate event-store table.
"""
import logging

logger = logging.getLogger("nightowl.jobs")

JOB_QUEUED = "JOB_QUEUED"
JOB_STARTED = "JOB_STARTED"
JOB_PAGE_OPENED = "JOB_PAGE_OPENED"
JD_EXTRACTED = "JD_EXTRACTED"
JOB_ANALYZED = "JOB_ANALYZED"
# Phase 7D: emitted once JobMatchingService (Phase 7C) has produced a
# recommendation for this job, whether or not it clears the configured
# automatic-application threshold.
JOB_MATCHED = "JOB_MATCHED"
RESUME_SELECTED = "RESUME_SELECTED"
APPLICATION_FOUND = "APPLICATION_FOUND"
APPLICATION_STARTED = "APPLICATION_STARTED"
WAITING_FOR_HUMAN = "WAITING_FOR_HUMAN"
CAPTCHA_DETECTED = "CAPTCHA_DETECTED"
AUTH_REQUIRED = "AUTH_REQUIRED"
EMAIL_VERIFICATION_REQUIRED = "EMAIL_VERIFICATION_REQUIRED"
EMAIL_VERIFICATION_RESOLVED = "EMAIL_VERIFICATION_RESOLVED"
FORM_FILLING = "FORM_FILLING"
READY_TO_SUBMIT = "READY_TO_SUBMIT"
SUBMISSION_STARTED = "SUBMISSION_STARTED"
SUBMISSION_CONFIRMED = "SUBMISSION_CONFIRMED"
SUBMISSION_UNCONFIRMED = "SUBMISSION_UNCONFIRMED"
JOB_COMPLETED = "JOB_COMPLETED"
JOB_FAILED = "JOB_FAILED"


def emit(event: str, queue_item_id, **extra) -> None:
    logger.info(event, extra={"event": event, "queue_item_id": str(queue_item_id), **extra})
