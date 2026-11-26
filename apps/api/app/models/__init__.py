"""SQLAlchemy model registry.

Domain models (organizations, users, roles, tickets, knowledge sources, etc.)
will be imported here as modules are introduced so Alembic autogenerate
discovers all metadata automatically.
"""

from app.db.base import Base

__all__ = ["Base"]
