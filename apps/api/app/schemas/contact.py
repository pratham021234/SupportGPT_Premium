"""Pydantic v2 schemas for public contact enquiries."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator

EnquiryType = Literal["sales", "product", "partnership", "general"]
DeliveryStatus = Literal["persisted_email_unconfigured", "persisted_email_queued"]


class ContactSubmissionCreate(BaseModel):
    """Validated payload for public contact enquiry submissions."""

    full_name: str = Field(min_length=2, max_length=120)
    work_email: EmailStr
    company: str = Field(min_length=1, max_length=160)
    enquiry_type: EnquiryType
    subject: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=15, max_length=5000)
    website: str = Field(default="", max_length=200)

    @field_validator("full_name", "company", "subject", "message", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("work_email", mode="after")
    @classmethod
    def _normalize_email(cls, value: EmailStr) -> str:
        return value.strip().lower()


class ContactSubmissionResponse(BaseModel):
    """Truthful confirmation payload returned after enquiry persistence."""

    id: UUID
    status: Literal["recorded"]
    delivery_status: DeliveryStatus
    email_delivery_configured: bool
    message: str
    created_at: datetime
