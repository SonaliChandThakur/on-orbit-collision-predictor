"""Uniform error envelope so the frontend has one shape to handle."""

from __future__ import annotations

import logging

from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)


class EngineError(Exception):
    """Raised when the collision engine cannot assess a conjunction."""


def api_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)

    if response is None:
        # Not a DRF exception: let Django's handler produce the 500 so the
        # traceback still reaches the logs, but record what we were doing.
        logger.exception("Unhandled error in %s", context.get("view"))
        return None

    detail = response.data
    if isinstance(detail, dict) and "detail" in detail and len(detail) == 1:
        message = str(detail["detail"])
        errors = None
    elif isinstance(detail, dict):
        message = "The request could not be processed."
        errors = detail
    else:
        message = "The request could not be processed."
        errors = {"non_field_errors": detail}

    response.data = {
        "error": {
            "message": message,
            "status": response.status_code,
            "errors": errors,
        }
    }
    return response
