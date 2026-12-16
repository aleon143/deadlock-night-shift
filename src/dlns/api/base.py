"""Shared pydantic configuration for deadlock-api response models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

TeamNumber = Literal[0, 1]
"""Raw team number used throughout the API payload (``0`` = Team0, ``1`` = Team1)."""


class ApiModel(BaseModel):
    """Base class for every API model.

    * ``extra="ignore"``: the API adds fields over time; unknown fields are dropped, not errors.
    * ``strict=True``: no silent coercion (a string where an int belongs fails loudly).
    * ``frozen=True``: parsed payloads are read-only values.

    Fields declared without a default are required: a missing key raises a ``ValidationError``.
    Fields typed ``X | None`` without a default must be present but may be ``null``.
    """

    model_config = ConfigDict(extra="ignore", strict=True, frozen=True)
