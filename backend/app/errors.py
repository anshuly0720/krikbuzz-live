"""One shape for every error the API returns on purpose.

Why: {"detail": {"code": "...", "message": "..."}} lets the web app decide by code
("email_taken") and show the message, instead of matching on English text.
"""

from fastapi import HTTPException


def api_error(
    status: int, code: str, message: str, headers: dict[str, str] | None = None, **extra: str
) -> HTTPException:
    detail = {"code": code, "message": message} | extra
    return HTTPException(status, detail=detail, headers=headers)


def too_many_requests(retry_after: int) -> HTTPException:
    return api_error(
        429,
        "rate_limited",
        f"Too many requests. Try again in {retry_after} seconds.",
        headers={"Retry-After": str(retry_after)},
    )
