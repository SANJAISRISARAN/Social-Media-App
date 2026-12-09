"""Custom Python decorators for authentication and role-based access control."""

from __future__ import annotations

import functools
import inspect
from typing import Any, Callable, Optional

from fastapi import HTTPException, status

from backend.models import User


def _extract_current_user(args: tuple[Any, ...], kwargs: dict[str, Any]) -> Optional[User]:
    """Locate the User instance from function arguments."""
    if "current_user" in kwargs and isinstance(kwargs["current_user"], User):
        return kwargs["current_user"]
    for value in kwargs.values():
        if isinstance(value, User):
            return value
    for arg in args:
        if isinstance(arg, User):
            return arg
    return None


def _raise_auth_error(status_code: int, message: str, is_http_context: bool = True) -> None:
    if is_http_context:
        raise HTTPException(status_code=status_code, detail=message)
    raise PermissionError(message)


def login_required(func: Callable[..., Any]) -> Callable[..., Any]:
    """Decorator enforcing that an authenticated, active User is present."""

    if inspect.iscoroutinefunction(func):

        @functools.wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            user = _extract_current_user(args, kwargs)
            if user is None or not user.is_active:
                _raise_auth_error(
                    status.HTTP_401_UNAUTHORIZED,
                    "Authentication required to perform this action.",
                )
            return await func(*args, **kwargs)

        return async_wrapper

    @functools.wraps(func)
    def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
        user = _extract_current_user(args, kwargs)
        if user is None or not user.is_active:
            raise PermissionError("Authentication required to perform this action.")
        return func(*args, **kwargs)

    return sync_wrapper


def admin_required(func: Callable[..., Any]) -> Callable[..., Any]:
    """Decorator enforcing that the current User holds administrator privileges."""

    if inspect.iscoroutinefunction(func):

        @functools.wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            user = _extract_current_user(args, kwargs)
            if user is None or not user.is_active:
                _raise_auth_error(
                    status.HTTP_401_UNAUTHORIZED,
                    "Authentication required.",
                )
            if not user.is_admin():
                _raise_auth_error(
                    status.HTTP_403_FORBIDDEN,
                    "Administrator privileges are required.",
                )
            return await func(*args, **kwargs)

        return async_wrapper

    @functools.wraps(func)
    def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
        user = _extract_current_user(args, kwargs)
        if user is None or not user.is_active:
            raise PermissionError("Authentication required.")
        if not user.is_admin():
            raise PermissionError("Administrator privileges are required.")
        return func(*args, **kwargs)

    return sync_wrapper


def permission_required(permission: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Parameterized decorator checking that the current User holds a specific permission."""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                user = _extract_current_user(args, kwargs)
                if user is None or not user.is_active:
                    _raise_auth_error(
                        status.HTTP_401_UNAUTHORIZED,
                        "Authentication required.",
                    )
                if not user.has_permission(permission):
                    _raise_auth_error(
                        status.HTTP_403_FORBIDDEN,
                        f"Missing required permission: '{permission}'.",
                    )
                return await func(*args, **kwargs)

            return async_wrapper

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            user = _extract_current_user(args, kwargs)
            if user is None or not user.is_active:
                raise PermissionError("Authentication required.")
            if not user.has_permission(permission):
                raise PermissionError(f"Missing required permission: '{permission}'.")
            return func(*args, **kwargs)

        return sync_wrapper

    return decorator
