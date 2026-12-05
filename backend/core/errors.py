"""Domain-level exceptions and their HTTP mapping."""

from __future__ import annotations


class ISLException(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, detail: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail


class ModelUnavailableError(ISLException):
    status_code = 503
    code = "model_unavailable"


class ValidationError(ISLException):
    status_code = 422
    code = "validation_error"


class NotFoundError(ISLException):
    status_code = 404
    code = "not_found"


class MediaError(ISLException):
    status_code = 415
    code = "unsupported_media"
