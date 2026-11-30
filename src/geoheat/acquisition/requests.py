"""Retry bounded, read-only Earth Engine requests with classified failures."""

from collections.abc import Callable
from time import sleep

from geoheat.errors import EarthEngineError


def read_earth_engine[Result](
    operation: Callable[[], Result], label: str, *, pause: Callable[[float], None] = sleep
) -> Result:
    """Retry transient reads only. Do not call this wrapper for export submission."""
    for attempt in range(3):
        try:
            return operation()
        except Exception as error:
            response = getattr(error, "resp", None)
            status = getattr(response, "status", None)
            detail = str(error).lower()
            quota = status == 429 or any(
                word in detail
                for word in (
                    "quota",
                    "too many requests",
                    "resource exhausted",
                    "too many concurrent",
                )
            )
            temporary = (
                status in {500, 502, 503, 504}
                or isinstance(error, TimeoutError | ConnectionError)
                or any(
                    word in detail for word in ("timed out", "temporarily unavailable", "deadline")
                )
            )
            if status == 401 or any(
                term in detail
                for term in (
                    "unauthenticated",
                    "invalid credentials",
                    "authentication credential",
                )
            ):
                raise EarthEngineError(
                    f"{label}: authenticate with an authorized account."
                ) from None
            if status == 403 and not quota or "permission denied" in detail:
                raise EarthEngineError(
                    f"{label}: Earth Engine project access was denied."
                ) from None
            if not (quota or temporary):
                raise EarthEngineError(f"{label}: Earth Engine rejected the request.") from None
            if attempt == 2:
                reason = "quota or rate limit" if quota else "timeout or transient service error"
                raise EarthEngineError(f"{label}: {reason} after three attempts.") from None
            pause(float(2**attempt))
    raise AssertionError("Unreachable retry state")
