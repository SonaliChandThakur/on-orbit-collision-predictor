"""Audit-trail helpers.

Lives in ``accounts`` because :class:`~accounts.models.ActivityLog` does, but it
is imported by every app that records a user action.
"""

from __future__ import annotations

import logging

from .models import ActivityLog

logger = logging.getLogger(__name__)


def client_ip(request) -> str | None:
    """Best-effort client IP, honouring a single upstream proxy."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_activity(request, action: str, description: str = "", **metadata) -> None:
    """Write an audit entry. Never allowed to break the request it describes."""
    try:
        actor = getattr(request, "user", None)
        ActivityLog.objects.create(
            actor=actor if getattr(actor, "is_authenticated", False) else None,
            action=action,
            description=description[:300],
            metadata=metadata,
            ip_address=client_ip(request),
        )
    except Exception:  # pragma: no cover - auditing must not surface to the client
        logger.exception("Failed to write activity log entry for action=%s", action)
