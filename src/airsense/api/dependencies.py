"""Reusable FastAPI dependencies."""

from fastapi import HTTPException, status

from airsense.api.repository import get_city


def require_city(city_id: str) -> str:
    """Reject requests for unknown city identifiers."""
    city = get_city(city_id)

    if city is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown city: {city_id}",
        )

    return city_id
