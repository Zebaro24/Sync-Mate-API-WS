"""Ошибки Rezka с готовым HTTP-статусом: клиент получает понятную причину вместо 500."""

from fastapi import HTTPException


class RezkaError(HTTPException):
    status = 502
    message = "Rezka request failed"

    def __init__(self, message: str | None = None) -> None:  # noqa: B042 — статус задаёт класс
        super().__init__(status_code=self.status, detail=message or self.message)


class RezkaBadResponse(RezkaError):
    message = "Rezka returned an unexpected response"


class RezkaNetworkError(RezkaError):
    message = "Rezka is not reachable"


class RezkaBadUrl(RezkaError):
    status = 422
    message = "movie_url must be a link to a Rezka title page"


class RezkaAuthError(RezkaError):
    message = "Rezka login failed: check REZKA_LOGIN and REZKA_PASSWORD"


class RezkaPremiumOnly(RezkaError):
    status = 402
    message = "Rezka gives this voice to Premium accounts only"


class RezkaUnavailable(RezkaError):
    status = 451
    message = (
        "Rezka does not serve this video to the server's region or account. "
        "Set a Rezka account and send X-Api-Token, or set PROXIES_LIST."
    )
