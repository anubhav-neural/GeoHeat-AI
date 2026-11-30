"""Initialize Earth Engine with Google-managed credentials."""

import os
from typing import Any, Protocol

from geoheat.errors import EarthEngineError


class EarthEngineClient(Protocol):
    def Authenticate(self) -> bool | None: ...  # noqa: N802

    def Initialize(self, *, project: str) -> None: ...  # noqa: N802


def initialize(
    project: str | None = None,
    *,
    authenticate: bool = False,
    client: EarthEngineClient | None = None,
) -> None:
    """Use existing credentials by default and authenticate only when explicitly requested."""
    project_id = (project if project is not None else os.getenv("GEOHEAT_EE_PROJECT", "")).strip()
    if not project_id:
        raise EarthEngineError("Set GEOHEAT_EE_PROJECT or provide an Earth Engine Cloud project")
    if client is None:
        client = sdk()
    try:
        if authenticate:
            client.Authenticate()
        client.Initialize(project=project_id)
    except Exception:
        raise EarthEngineError(
            "Earth Engine initialization failed. Verify Google credentials and project access."
        ) from None


def sdk() -> Any:
    """Import the optional Earth Engine SDK only when it is used."""
    try:
        import ee
    except ImportError:
        raise EarthEngineError("Install the optional earthengine extra") from None
    return ee
