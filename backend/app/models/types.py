"""Column helpers."""

from __future__ import annotations

from enum import Enum as PyEnum

from sqlalchemy import Enum


def enum_column(enum_cls: type[PyEnum], name: str | None = None) -> Enum:
    """Portable enum: stored as VARCHAR with a CHECK constraint (no native PG enum type).

    Pass `name` when the same enum is used for two columns of one table, because PostgreSQL
    (unlike SQLite) rejects two CHECK constraints with the same name.
    """
    return Enum(
        enum_cls,
        name=name or enum_cls.__name__.lower(),
        native_enum=False,
        length=32,
        validate_strings=True,
        create_constraint=True,
        values_callable=lambda members: [m.value for m in members],
    )
