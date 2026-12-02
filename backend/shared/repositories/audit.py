from __future__ import annotations

from sqlalchemy.orm import Session

from app.infrastructure.database.models import AuditLog


def write_audit(
    db: Session,
    event_type: str,
    message: str,
    *,
    severity: str = "INFO",
    actor: str = "SYSTEM",
    metadata: dict[str, object] | None = None,
) -> AuditLog:
    record = AuditLog(
        event_type=event_type,
        severity=severity,
        actor=actor,
        message=message,
        metadata_json=metadata or {},
    )
    db.add(record)
    db.flush()
    return record

