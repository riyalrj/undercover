"""Who is signed in, from the access token that Supabase Auth gave the dashboard.

The project's public keys check the token, so the backend needs no secret.
"""

import os
from functools import cache
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient, PyJWKClientConnectionError, PyJWTError, decode

from backend import records
from backend.database import connect
from backend.models import Handler

ALGORITHMS = ["ES256", "RS256"]
# A computer whose clock is a little slow would otherwise refuse a new sign-in.
LEEWAY_SECONDS = 30

Token = Annotated[
    HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
]


@cache
def public_keys(supabase: str) -> PyJWKClient:
    """Return the project's public keys, which are fetched again every few minutes."""
    return PyJWKClient(f"{supabase}/auth/v1/.well-known/jwks.json", timeout=10)


def email_in(token: str) -> str:
    """Return the email address in a token that Supabase signed for a person."""
    key = public_keys(os.environ["VITE_SUPABASE_URL"]).get_signing_key_from_jwt(token)
    claims = decode(
        token,
        key,
        algorithms=ALGORITHMS,
        audience="authenticated",
        leeway=LEEWAY_SECONDS,
    )
    return claims["email"]


def signed_in(token: Token) -> Handler:
    """Return the handler who is signed in, or refuse the request."""
    if token is None:
        raise HTTPException(401, "Sign in to do this.")
    try:
        email = email_in(token.credentials)
    except PyJWKClientConnectionError as error:
        problem = "Your sign-in can't be checked just now. Try again in a minute."
        raise HTTPException(503, problem) from error
    except PyJWTError as error:
        problem = "Your sign-in has ended. Sign in again to do this."
        raise HTTPException(401, problem) from error
    with connect() as db:
        handler = records.find_handler(db, email)
    if handler is None:
        raise HTTPException(403, f"{email} isn't one of our claims handlers.")
    return handler


SignedIn = Annotated[Handler, Depends(signed_in)]


def senior(handler: SignedIn) -> Handler:
    """Return the handler who is signed in, if they may sign off over the limit."""
    if not handler.can_approve_over_limit:
        raise HTTPException(
            403,
            f"{handler.name} can't do this. It needs a handler who can sign off "
            "payouts over the limit.",
        )
    return handler


Senior = Annotated[Handler, Depends(senior)]
