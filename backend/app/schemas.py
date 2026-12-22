"""Request and response bodies (Pydantic models).

Why: FastAPI validates incoming JSON against these and answers 422 by itself when
it doesn't fit. Unknown fields are ignored, so {"role": "admin"} in a signup body
simply has no effect.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

# Postgres text can't hold the NUL character, so refuse it here (422) instead of failing later (500)
NO_NUL = r"^[^\x00]*$"

# Deliberately simple: one @ and a dot in the domain. Strict validators reject
# addresses like fan@krik.test, which are normal in tests.
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=254,
        pattern=r"^[^@\s\x00]+@[^@\s\x00]+\.[^@\s\x00]+$",
    ),
]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50, pattern=NO_NUL)
]
Password = Annotated[str, StringConstraints(min_length=6, max_length=128)]


class SignupIn(BaseModel):
    email: Email
    password: Password
    name: Name


class LoginIn(BaseModel):
    # No format rules here: a badly formed email is just a failed login (401)
    email: Annotated[
        str,
        StringConstraints(strip_whitespace=True, to_lower=True, max_length=254, pattern=NO_NUL),
    ]
    password: Annotated[str, StringConstraints(max_length=128)]


class UserOut(BaseModel):
    """What the outside world may see of a user: the password hash is not here, so it can't leak."""

    model_config = ConfigDict(from_attributes=True)  # can be built from a User row

    id: int
    email: str
    name: str
    role: str


class AuthOut(BaseModel):
    token: str
    user: UserOut
