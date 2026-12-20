"""How a rule turns a request down."""

from typing import NoReturn

from fastapi import HTTPException


def refuse(reason: str) -> NoReturn:
    """Turn down a request that breaks a rule."""
    raise HTTPException(409, reason)
