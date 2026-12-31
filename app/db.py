"""Saved cases."""

from datetime import datetime, timezone

from sqlalchemy import JSON, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Base(DeclarativeBase):
    pass


class CaseRow(Base):
    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[str] = mapped_column(String(40))
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(200))
    case: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)


class CaseStore:
    def __init__(self, url: str):
        self.engine = create_engine(url)
        Base.metadata.create_all(self.engine)

    def save(self, provider: str, model: str, case: dict, result: dict) -> CaseRow:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        row = CaseRow(created_at=now, provider=provider, model=model, case=case, result=result)
        with Session(self.engine, expire_on_commit=False) as session:
            session.add(row)
            session.commit()
        return row

    def get(self, case_id: int) -> CaseRow | None:
        with Session(self.engine) as session:
            return session.get(CaseRow, case_id)

    def latest(self, limit: int = 50) -> list[CaseRow]:
        with Session(self.engine) as session:
            return list(session.scalars(select(CaseRow).order_by(CaseRow.id.desc()).limit(limit)))
