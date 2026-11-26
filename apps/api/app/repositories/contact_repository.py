"""Persistence operations for contact enquiries."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.contact_message import ContactMessage


class ContactRepository:
    """Encapsulates SQL queries for ContactMessage entities."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_recent_by_fingerprint(
        self,
        *,
        fingerprint: str,
        since: datetime,
    ) -> ContactMessage | None:
        """Return an existing matching enquiry created within the deduplication window."""
        stmt = (
            select(ContactMessage)
            .where(
                ContactMessage.submission_fingerprint == fingerprint,
                ContactMessage.created_at >= since,
            )
            .order_by(ContactMessage.created_at.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, entry: ContactMessage) -> ContactMessage:
        """Persist and refresh a new ContactMessage record."""
        self._session.add(entry)
        await self._session.commit()
        await self._session.refresh(entry)
        return entry
