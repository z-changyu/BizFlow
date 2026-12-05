"""Declarative base shared by all ORM models.

The naming convention keeps future constraints stable. Tables created by the
hand-written P0 migration ``0001_initial`` declare their constraint and index
names explicitly, because those names already exist in PostgreSQL and must not
drift when ``alembic check`` compares metadata with the database.
"""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
