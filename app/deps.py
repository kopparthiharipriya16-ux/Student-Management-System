
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, Request
from sqlmodel import Session

from app.database import get_session
from app.models.users import User, Role
from app.security import decode_access_token


def get_current_user(
    request: Request,
    session: Session = Depends(get_session),
) -> User:
    token = request.cookies.get("access_token")

    if not token:
        raise HTTPException(
            status_code=303,
            headers={"Location": "/login"},
        )

    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=303,
            headers={"Location": "/login"},
        )

    user = session.get(User, user_id)

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=303,
            headers={"Location": "/login"},
        )

    return user


def require_role(*allowed_roles: Role) -> Callable:
    """Return a dependency that permits only the specified roles."""

    def role_checker(
        user: User = Depends(get_current_user),
    ) -> User:
        allowed_values = {
            role.value if isinstance(role, Role) else str(role)
            for role in allowed_roles
        }

        user_role = (
            user.role.value
            if isinstance(user.role, Role)
            else str(user.role)
        )

        if user_role not in allowed_values:
            raise HTTPException(
                status_code=403,
                detail=(
                    "<!DOCTYPE html>"
                    "<html><head><title>Access denied</title>"
                    '<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">'
                    "</head><body class='bg-light'>"
                    "<div class='container py-5 text-center'>"
                    "<h1>Not allowed</h1>"
                    "<p class='lead'>You are not allowed to view this page with your role.</p>"
                    "<a class='btn btn-primary' href='/login'>Back to login</a>"
                    "</div></body></html>"
                ),
            )

        return user

    return role_checker
