"""SQLAlchemy model registry.

All ORM models must be imported here so Alembic autogenerate discovers their
table metadata automatically.
"""

from app.db.base import Base
from app.models.contact_message import ContactMessage

__all__ = ["Base", "ContactMessage"]
