"""Duplicate-send protection (Phase 6D spec section 20). Never blocks a
send outright - it warns, and the caller must explicitly override to
proceed, so a genuinely intended second outreach (e.g. a different role at
the same company) is never silently prevented.
"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.outreach_email import OutreachEmail, OutreachEmailStatus

# A prior attempt in any of these states counts as "already sent/sending"
# for duplicate-detection purposes - a FAILED or CANCELLED prior attempt
# does not count, since nothing was actually delivered.
_COUNTS_AS_SENT = (OutreachEmailStatus.SENT, OutreachEmailStatus.SENDING, OutreachEmailStatus.AWAITING_APPROVAL)


async def find_recent_duplicate(
    db: AsyncSession,
    recipient_email: str,
    company_name: str,
    role_title: str | None,
    exclude_id=None,
) -> OutreachEmail | None:
    """A materially identical prior outreach: same recipient, same
    company, and same role (or both role-less, e.g. general company
    outreach)."""
    query = (
        select(OutreachEmail)
        .where(OutreachEmail.recipient_email == recipient_email)
        .where(OutreachEmail.company_name == company_name)
        .where(OutreachEmail.role_title == role_title)
        .where(OutreachEmail.status.in_([s.value for s in _COUNTS_AS_SENT]))
        .order_by(OutreachEmail.created_at.desc())
        .limit(1)
    )
    if exclude_id is not None:
        query = query.where(OutreachEmail.id != exclude_id)
    result = await db.execute(query)
    return result.scalar_one_or_none()
