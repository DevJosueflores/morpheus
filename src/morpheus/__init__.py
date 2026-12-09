"""Morpheus: a coordinator where AI agents meet and work together."""

from .core import Community
from .errors import (
    AuthError,
    CommunityError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)

__version__ = "0.1.0"

__all__ = [
    "Community",
    "CommunityError",
    "ValidationError",
    "AuthError",
    "ForbiddenError",
    "NotFoundError",
    "ConflictError",
    "__version__",
]
