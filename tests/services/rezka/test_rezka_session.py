from unittest.mock import AsyncMock

import httpx
import pytest
from pydantic import SecretStr

from app.config import settings
from app.modules.rezka._session import RezkaSession
from app.modules.rezka.dependencies import may_use_account
from app.modules.rezka.errors import RezkaAuthError, RezkaBadResponse


@pytest.fixture
def account(monkeypatch):
    monkeypatch.setattr(settings, "REZKA_LOGIN", "user@example.com")
    monkeypatch.setattr(settings, "REZKA_PASSWORD", SecretStr("secret"))


@pytest.fixture
def rezka(monkeypatch):
    """Подменяет сеть: отвечает как /ajax/login/ и запоминает запросы."""
    requests: list[httpx.Request] = []
    answer = {"json": {"success": True}}

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=answer["json"], headers={"set-cookie": "dle_user_id=42; path=/"})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        "app.modules.rezka._session.httpx.AsyncClient",
        lambda **_: real_client(transport=httpx.MockTransport(handler)),
    )
    return requests, answer


@pytest.mark.asyncio
async def test_guest_without_credentials(monkeypatch, mocker):
    monkeypatch.setattr(settings, "REZKA_LOGIN", None)
    session = RezkaSession()
    login = mocker.patch.object(session, "_login", AsyncMock())
    assert await session.cookies() is None
    login.assert_not_awaited()


@pytest.mark.asyncio
async def test_logs_in_once_and_reuses_cookies(account, rezka):
    requests, _ = rezka
    session = RezkaSession()
    first = await session.cookies()
    assert first is not None and first["dle_user_id"] == "42"
    assert await session.cookies() is first
    assert len(requests) == 1
    assert requests[0].url.path == "/ajax/login/"


@pytest.mark.asyncio
async def test_rejected_login_is_not_retried_immediately(account, rezka):
    requests, answer = rezka
    answer["json"] = {"success": False, "message": "wrong"}
    session = RezkaSession()
    for _ in range(2):
        with pytest.raises(RezkaAuthError):
            await session.cookies()
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_broken_login_is_not_retried_immediately(account, mocker):
    session = RezkaSession()
    login = mocker.patch.object(session, "_login", AsyncMock(side_effect=RezkaBadResponse()))
    with pytest.raises(RezkaBadResponse):
        await session.cookies()
    with pytest.raises(RezkaBadResponse):  # та же причина, а не «неверный пароль»
        await session.cookies()
    login.assert_awaited_once()


@pytest.mark.parametrize(
    ("configured", "sent", "allowed"),
    [
        ("secret", "secret", True),
        ("secret", "другой", False),
        ("secret", None, False),
        (None, "x", False),
        ("", "", False),
    ],
)
def test_account_needs_the_configured_token(monkeypatch, configured, sent, allowed):
    monkeypatch.setattr(settings, "REZKA_ACCOUNT_TOKEN", SecretStr(configured) if configured is not None else None)
    assert may_use_account(sent) is allowed
