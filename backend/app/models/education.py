"""Education models — issue #34."""
from datetime import datetime
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class EducationModule(Base):
    __tablename__ = "education_modules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(20), nullable=False)  # "basic" | "advanced"
    content_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    progress: Mapped[list["EducationProgress"]] = relationship(
        "EducationProgress", back_populates="module", cascade="all, delete-orphan"
    )


class EducationProgress(Base):
    __tablename__ = "education_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "module_id", name="uq_edu_progress"),
    )

    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    module_id: Mapped[int] = mapped_column(Integer, ForeignKey("education_modules.id", ondelete="CASCADE"), primary_key=True)
    completed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    quiz_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    module: Mapped["EducationModule"] = relationship("EducationModule", back_populates="progress")
