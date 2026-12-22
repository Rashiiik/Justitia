"""Validated field types shared by the request models."""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BeforeValidator, Field

MIN_PASSWORD = 12
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _email(value: str) -> str:
    value = value.strip().lower()
    if len(value) > 254 or not _EMAIL.fullmatch(value):
        raise ValueError("Enter a valid email address.")
    return value


def _new_password(value: str) -> str:
    if len(value) < MIN_PASSWORD:
        raise ValueError(f"Use at least {MIN_PASSWORD} characters.")
    if len(value) > 256:
        raise ValueError("Use at most 256 characters.")
    return value


def _name(value: str) -> str:
    value = " ".join(value.split())
    if not 1 <= len(value) <= 120:
        raise ValueError("Enter a name of up to 120 characters.")
    return value


def _code(value: str) -> str:
    value = "".join(value.split())
    if not re.fullmatch(r"[0-9]{6}", value):
        raise ValueError("Enter the 6-digit code from your authenticator app.")
    return value


def _ticked(value: bool) -> bool:
    if not value:
        raise ValueError("Save your recovery key, then tick this box.")
    return value


def _blank_to_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


Email = Annotated[str, AfterValidator(_email)]
NewPassword = Annotated[str, AfterValidator(_new_password)]
# An existing password is only ever compared, so it is not checked against today's rules.
Password = Annotated[str, Field(max_length=1024)]
Name = Annotated[str, AfterValidator(_name)]
Code = Annotated[str, AfterValidator(_code)]
RecoverySaved = Annotated[bool, AfterValidator(_ticked)]
OptionalText = Annotated[
    Annotated[str, Field(max_length=200)] | None, BeforeValidator(_blank_to_none)
]
Role = Literal["admin", "senior", "junior", "clerk"]
