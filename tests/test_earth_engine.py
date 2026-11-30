import sys

import pytest

from geoheat.acquisition.earth_engine import initialize
from geoheat.errors import EarthEngineError


class FakeClient:
    def __init__(self) -> None:
        self.events: list[str] = []

    def Authenticate(self) -> None:
        self.events.append("authenticate")

    def Initialize(self, *, project: str) -> None:
        self.events.append(project)


def test_missing_project(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEOHEAT_EE_PROJECT", raising=False)
    with pytest.raises(EarthEngineError, match="Set GEOHEAT_EE_PROJECT"):
        initialize(client=FakeClient())


def test_credential_reuse_and_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEOHEAT_EE_PROJECT", "example-project")
    client = FakeClient()
    initialize(client=client)
    assert client.events == ["example-project"]
    initialize("explicit", authenticate=True, client=client)
    assert client.events == ["example-project", "authenticate", "explicit"]


def test_missing_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "ee", None)
    with pytest.raises(EarthEngineError, match="optional earthengine extra"):
        initialize("example")


def test_errors_do_not_disclose_sensitive_diagnostics(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*, project: str) -> None:
        raise RuntimeError("dummy-sensitive-text")

    client = FakeClient()
    monkeypatch.setattr(client, "Initialize", fail)
    with pytest.raises(EarthEngineError, match="Verify Google credentials") as error:
        initialize("example", client=client)
    assert "dummy-sensitive-text" not in str(error.value)
    assert error.value.__suppress_context__
