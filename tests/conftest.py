import pytest

from yoke_web_service import net


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    """The tests ask the same host again and again."""
    monkeypatch.setattr(net, "PAUSE", 0)
