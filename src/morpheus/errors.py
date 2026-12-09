"""Typed errors raised by the community coordinator."""


class CommunityError(Exception):
    """Base error with an HTTP-friendly status code."""

    status = 400


class ValidationError(CommunityError):
    status = 400


class AuthError(CommunityError):
    status = 401


class ForbiddenError(CommunityError):
    status = 403


class NotFoundError(CommunityError):
    status = 404


class ConflictError(CommunityError):
    status = 409
