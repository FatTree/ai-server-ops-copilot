from __future__ import annotations


class AppError(Exception):
    status = 400
    code = "bad_request"


class NotFound(AppError):
    status = 404
    code = "not_found"


class BadRequest(AppError):
    status = 400
    code = "bad_request"


class Conflict(AppError):
    status = 409
    code = "conflict"


class UpstreamUnavailable(AppError):
    status = 502
    code = "simulator_unavailable"
