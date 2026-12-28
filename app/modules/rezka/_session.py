import asyncio
import logging
import time

import httpx

from app.config import settings
from app.modules.rezka._base import _DEFAULT_TIMEOUT, AJAX_HEADERS, RezkaBase
from app.modules.rezka.errors import RezkaAuthError, RezkaBadResponse, RezkaError

logger = logging.getLogger(__name__)

_SESSION_TTL = 6 * 60 * 60
# После любой неудачи не повторяем вход сразу: частые попытки могут заблокировать аккаунт.
_FAILURE_COOLDOWN = 5 * 60
_RETRY_AFTER = 20


class RezkaSession(RezkaBase):
    """Cookies аккаунта Rezka: один вход на процесс, обновление по TTL. Без логина — гость (None)."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._cookies: httpx.Cookies | None = None
        self._logged_in_at = 0.0
        self._failure: tuple[float, RezkaError] | None = None

    async def cookies(self) -> httpx.Cookies | None:
        if not settings.REZKA_LOGIN or not settings.REZKA_PASSWORD:
            return None
        async with self._lock:
            now = time.monotonic()
            if self._cookies is not None and now - self._logged_in_at < _SESSION_TTL:
                return self._cookies
            if self._failure is not None and now < self._failure[0]:
                raise type(self._failure[1])(self._failure[1].detail)  # та же причина, что и в первый раз
            try:
                self._cookies = await self._login(settings.REZKA_LOGIN, settings.REZKA_PASSWORD.get_secret_value())
            except RezkaError as exc:
                # Отказ в пароле сам не пройдёт, а сбой сети или антибот — скорее всего да.
                pause = _FAILURE_COOLDOWN if isinstance(exc, RezkaAuthError) else _RETRY_AFTER
                self._failure = (time.monotonic() + pause, exc)
                raise
            self._logged_in_at, self._failure = now, None
            return self._cookies

    async def _login(self, login: str, password: str) -> httpx.Cookies:
        async with httpx.AsyncClient(proxy=self._get_random_proxy(), timeout=_DEFAULT_TIMEOUT) as client:
            try:
                response = await client.post(
                    self.URL.join("/ajax/login/"),
                    data={"login_name": login, "login_password": password, "login_not_save": 0},
                    headers=AJAX_HEADERS,
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                logger.warning("Rezka login request failed: %s", type(exc).__name__)
                raise RezkaBadResponse("Rezka login request failed") from exc
            payload = self._parse_response(response, is_json=True)
            if not isinstance(payload, dict) or not payload.get("success"):
                logger.warning("Rezka rejected the configured account")
                raise RezkaAuthError()
            logger.info("Logged in to Rezka")
            return client.cookies
