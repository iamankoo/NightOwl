"""DB-only tests for app/jobs/queue_service.py - no browser involved."""
import pytest

from app.jobs import queue_service
from app.jobs.queue_service import QueueActionError
from app.jobs.schemas import QueueItemInput
from app.models.job_queue_item import QueueInputType, QueueStatus


async def test_add_single_url_creates_pending_item(db_session):
    result = await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1")
    )
    assert result.created is True
    assert result.item.status == QueueStatus.PENDING
    assert result.item.input_type == QueueInputType.URL
    assert result.item.normalized_url == "https://example.com/job/1"


async def test_add_multiple_urls_creates_multiple_items(db_session):
    results = await queue_service.add_items(
        db_session,
        [
            QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1"),
            QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/2"),
        ],
    )
    assert len(results) == 2
    assert all(r.created for r in results)
    assert results[0].item.id != results[1].item.id


async def test_add_company_name_creates_company_item(db_session):
    result = await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.COMPANY, value="Microsoft")
    )
    assert result.created is True
    assert result.item.input_type == QueueInputType.COMPANY
    assert result.item.input_value == "Microsoft"
    assert result.item.normalized_url is None


async def test_duplicate_url_is_rejected(db_session):
    first = await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1")
    )
    second = await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1/")
    )
    assert second.created is False
    assert second.duplicate_of == first.item.id


async def test_duplicate_detection_survives_tracking_params(db_session):
    first = await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1")
    )
    second = await queue_service.add_item(
        db_session,
        QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1?utm_source=linkedin"),
    )
    assert second.created is False
    assert second.duplicate_of == first.item.id


async def test_cancel_pending_item(db_session):
    created = await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1")
    )
    from app.db.repositories import job_queue_repository

    item = await job_queue_repository.get(db_session, created.item.id)
    cancelled = await queue_service.cancel_item(db_session, item)
    assert cancelled.status == QueueStatus.CANCELLED


async def test_cancel_non_pending_item_raises(db_session):
    from app.db.repositories import job_queue_repository

    created = await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1")
    )
    item = await job_queue_repository.get(db_session, created.item.id)
    await job_queue_repository.save(db_session, item, status=QueueStatus.PROCESSING)

    with pytest.raises(QueueActionError):
        await queue_service.cancel_item(db_session, item)


async def test_cancel_email_verification_item(db_session):
    """Phase 6C: the /gmail-aware dashboard offers a Cancel action while
    an item is WAITING_FOR_EMAIL_VERIFICATION - see queue_service's
    _CANCELLABLE_STATUSES."""
    from app.db.repositories import job_queue_repository

    created = await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1")
    )
    item = await job_queue_repository.get(db_session, created.item.id)
    await job_queue_repository.save(db_session, item, status=QueueStatus.WAITING_FOR_EMAIL_VERIFICATION)

    cancelled = await queue_service.cancel_item(db_session, item)
    assert cancelled.status == QueueStatus.CANCELLED


async def test_retry_failed_item_resets_to_pending(db_session):
    from app.db.repositories import job_queue_repository

    created = await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1")
    )
    item = await job_queue_repository.get(db_session, created.item.id)
    item = await job_queue_repository.save(
        db_session, item, status=QueueStatus.FAILED, error_message="Something broke", browser_session_id="abc"
    )

    retried = await queue_service.retry_item(db_session, item)
    assert retried.status == QueueStatus.PENDING
    assert retried.error_message is None
    assert retried.browser_session_id is None


async def test_retry_non_failed_item_raises(db_session):
    from app.db.repositories import job_queue_repository

    created = await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1")
    )
    item = await job_queue_repository.get(db_session, created.item.id)

    with pytest.raises(QueueActionError):
        await queue_service.retry_item(db_session, item)


async def test_delete_pending_item_succeeds(db_session):
    from app.db.repositories import job_queue_repository

    created = await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1")
    )
    item = await job_queue_repository.get(db_session, created.item.id)
    await queue_service.delete_item(db_session, item)

    assert await job_queue_repository.get(db_session, created.item.id) is None


async def test_delete_submitted_item_is_rejected(db_session):
    from app.db.repositories import job_queue_repository

    created = await queue_service.add_item(
        db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1")
    )
    item = await job_queue_repository.get(db_session, created.item.id)
    item = await job_queue_repository.save(db_session, item, status=QueueStatus.SUBMITTED)

    with pytest.raises(QueueActionError):
        await queue_service.delete_item(db_session, item)

    assert await job_queue_repository.get(db_session, item.id) is not None


async def test_queue_ordering_is_creation_order(db_session):
    from app.db.repositories import job_queue_repository

    await queue_service.add_item(db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1"))
    await queue_service.add_item(db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/2"))
    await queue_service.add_item(db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/3"))

    items = await job_queue_repository.list_all(db_session)
    urls = [i.job_url for i in items]
    assert urls == ["https://example.com/job/1", "https://example.com/job/2", "https://example.com/job/3"]


async def test_find_next_pending_returns_oldest_first(db_session):
    from app.db.repositories import job_queue_repository

    first = await queue_service.add_item(db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/1"))
    await queue_service.add_item(db_session, QueueItemInput(type=QueueInputType.URL, value="https://example.com/job/2"))

    next_item = await job_queue_repository.find_next_pending(db_session)
    assert next_item.id == first.item.id
