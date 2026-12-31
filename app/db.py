"""Saved cases."""

from datetime import datetime, timezone

from sqlalchemy import JSON, String, create_engine, inspect, select, text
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
    checks: Mapped[dict] = mapped_column(JSON, server_default="{}")


class CaseStore:
    def __init__(self, url: str):
        self.engine = create_engine(url)
        Base.metadata.create_all(self.engine)
        # Databases made before the safety rules lack this column.
        if "checks" not in {c["name"] for c in inspect(self.engine).get_columns("cases")}:
            with self.engine.begin() as connection:
                connection.execute(
                    text("ALTER TABLE cases ADD COLUMN checks JSON NOT NULL DEFAULT '{}'")
                )

    def save(
        self, provider: str, model: str, case: dict, result: dict, checks: dict
    ) -> CaseRow:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        row = CaseRow(
            created_at=now, provider=provider, model=model, case=case, result=result, checks=checks
        )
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
