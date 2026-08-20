"""Resume library ORM model."""
import enum

from sqlalchemy import BigInteger, Enum, String, Text
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class ExtractionStatus(str, enum.Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"


class Resume(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resumes"

    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)

    # Path is relative to the configured storage root, not an absolute
    # filesystem path, so storage can move (e.g. to object storage) later
    # without invalidating stored rows.
    file_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    file_type: Mapped[str] = mapped_column(String(10), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)

    # MySQL's plain TEXT caps out around 64KB, which multi-page resumes
    # with dense formatting can plausibly exceed; LONGTEXT (up to 4GB)
    # removes that ceiling. This is a deliberate MySQL-specific choice,
    # not a leftover Postgres assumption - Postgres TEXT has no such cap.
    extracted_text: Mapped[str | None] = mapped_column(LONGTEXT, nullable=True)
    extraction_status: Mapped[ExtractionStatus] = mapped_column(
        Enum(
            ExtractionStatus,
            name="extraction_status",
            native_enum=False,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=ExtractionStatus.PENDING,
    )
    extraction_error: Mapped[str | None] = mapped_column(Text, nullable=True)
