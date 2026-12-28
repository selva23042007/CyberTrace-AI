"""Repositories for indicators, source links, tags, and intra-case relationships."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.intelligence import Indicator, IndicatorSource, IndicatorTag, Relationship


class IndicatorRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, indicator_id: uuid.UUID) -> Indicator | None:
        return self._db.get(Indicator, indicator_id)

    def list_by_case(self, case_id: uuid.UUID) -> list[Indicator]:
        stmt = (
            select(Indicator)
            .where(Indicator.case_id == case_id)
            .order_by(Indicator.created_at.desc())
        )
        return list(self._db.scalars(stmt).all())

    def add(self, indicator: Indicator) -> Indicator:
        self._db.add(indicator)
        self._db.flush()
        return indicator

    def add_source(self, source: IndicatorSource) -> IndicatorSource:
        self._db.add(source)
        self._db.flush()
        return source

    def add_tag(self, tag: IndicatorTag) -> IndicatorTag:
        self._db.add(tag)
        self._db.flush()
        return tag


class RelationshipRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, relationship_id: uuid.UUID) -> Relationship | None:
        return self._db.get(Relationship, relationship_id)

    def list_by_case(self, case_id: uuid.UUID) -> list[Relationship]:
        stmt = (
            select(Relationship)
            .where(Relationship.case_id == case_id)
            .order_by(Relationship.created_at.desc())
        )
        return list(self._db.scalars(stmt).all())

    def add(self, relationship: Relationship) -> Relationship:
        self._db.add(relationship)
        self._db.flush()
        return relationship
