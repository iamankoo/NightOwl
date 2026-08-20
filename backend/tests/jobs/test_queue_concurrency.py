"""Phase 6F concurrency audit: two near-simultaneous
POST /api/jobs/queue/process-next callers must never claim the same
PENDING item (see app/db/repositories/job_queue_repository.py::find_next_pending's
SELECT ... FOR UPDATE SKIP LOCKED fix).

This test deliberately does NOT use the standard `db_session` fixture -
that fixture isolates each test inside a single connection/transaction
with a SAVEPOINT (see tests/conftest.py), so there is only ever one
"session" from MySQL's point of view and row-locking behavior between
concurrent transactions can't be observed. This test instead opens two
genuinely independent connections/transactions against the real engine,
proving the row lock actually holds across them - and cleans up the rows
it creates itself afterward, since it can't rely on the savepoint
rollback the other tests get for free.

Sessions here are built with expire_on_commit=False, matching
app/db/session.py's real AsyncSessionLocal factory exactly (the
`db_session` test fixture's stricter expire_on_commit=True is a
test-only, extra-cautious default - see its own docstring - not what
production requests actually use).

Each test holds session_1's transaction OPEN (uncommitted) with its row
lock in place while session_2 runs a full, real find_next_pending() call
against the SAME table - a genuine cross-transaction lock-contention
scenario, without needing true concurrent asyncio execution of two
AsyncSessions at once (which trips an unrelated SQLAlchemy
greenlet-reentrancy limitation when attempted via asyncio.gather).
"""
import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repositories import job_queue_repository
from app.models.job_queue_item import JobQueueItem, QueueInputType, QueueStatus


def _make_pending_item(url: str) -> JobQueueItem:
    return JobQueueItem(
        id=uuid.uuid4(),
        input_type=QueueInputType.URL,
        input_value=url,
        normalized_url=url,
        status=QueueStatus.PENDING,
    )


def _session(conn) -> AsyncSession:
    return AsyncSession(bind=conn, expire_on_commit=False)


async def test_second_claim_skips_the_row_locked_by_an_in_flight_first_claim(_engine):
    item_a = _make_pending_item(f"https://example.com/concurrency-test/{uuid.uuid4()}")
    item_b = _make_pending_item(f"https://example.com/concurrency-test/{uuid.uuid4()}")

    async with _engine.connect() as setup_conn:
        setup_session = _session(setup_conn)
        setup_session.add(item_a)
        setup_session.add(item_b)
        await setup_session.commit()
        item_a_id, item_b_id = item_a.id, item_b.id
        await setup_session.close()

    try:
        # Two independent connections = two independent MySQL
        # transactions, exactly like two separate HTTP requests each
        # getting their own pooled connection/session via Depends(get_db).
        async with _engine.connect() as conn_1, _engine.connect() as conn_2:
            session_1 = _session(conn_1)
            session_2 = _session(conn_2)

            # session_1 locks a row via the same SELECT ... FOR UPDATE
            # SKIP LOCKED find_next_pending uses, but deliberately does
            # NOT commit yet - its row lock stays held, simulating "still
            # processing" while a second request comes in.
            result_1 = await session_1.execute(
                select(JobQueueItem)
                .where(JobQueueItem.status == "pending")
                .order_by(JobQueueItem.sequence.asc())
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            locked_item = result_1.scalar_one()
            locked_item.status = QueueStatus.PROCESSING
            locked_item_id = locked_item.id
            assert locked_item_id in (item_a_id, item_b_id)
            # NOT committed - the row lock is still held in this open
            # transaction while session_2 runs below.

            # session_2 claims concurrently (from the DB's point of view,
            # session_1's transaction is still open and holding its lock)
            # via the real repository function under test.
            claimed_2 = await job_queue_repository.find_next_pending(session_2)

            assert claimed_2 is not None, "second caller must still claim the OTHER pending item, not hang or fail"
            assert claimed_2.id != locked_item_id, "two claims returned the SAME queue item"
            assert claimed_2.id in (item_a_id, item_b_id)
            assert claimed_2.status == QueueStatus.PROCESSING

            await session_1.commit()
            await session_1.close()
            await session_2.close()
    finally:
        async with _engine.connect() as cleanup_conn:
            cleanup_session = _session(cleanup_conn)
            await cleanup_session.execute(
                delete(JobQueueItem).where(JobQueueItem.id.in_([item_a.id, item_b.id]))
            )
            await cleanup_session.commit()
            await cleanup_session.close()


async def test_second_claim_gets_none_when_the_only_pending_item_is_locked(_engine):
    item = _make_pending_item(f"https://example.com/concurrency-test-single/{uuid.uuid4()}")

    async with _engine.connect() as setup_conn:
        setup_session = _session(setup_conn)
        setup_session.add(item)
        await setup_session.commit()
        item_id = item.id
        await setup_session.close()

    try:
        async with _engine.connect() as conn_1, _engine.connect() as conn_2:
            session_1 = _session(conn_1)
            session_2 = _session(conn_2)

            result_1 = await session_1.execute(
                select(JobQueueItem)
                .where(JobQueueItem.status == "pending")
                .order_by(JobQueueItem.sequence.asc())
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            locked_item = result_1.scalar_one()
            locked_item.status = QueueStatus.PROCESSING
            assert locked_item.id == item_id
            # NOT committed - lock held open.

            # Only one PENDING row existed and it's locked by session_1 -
            # session_2 must get None, never block/hang, never claim it.
            claimed_2 = await job_queue_repository.find_next_pending(session_2)
            assert claimed_2 is None

            await session_1.commit()
            await session_1.close()
            await session_2.close()
    finally:
        async with _engine.connect() as cleanup_conn:
            cleanup_session = _session(cleanup_conn)
            await cleanup_session.execute(delete(JobQueueItem).where(JobQueueItem.id == item_id))
            await cleanup_session.commit()
            await cleanup_session.close()
