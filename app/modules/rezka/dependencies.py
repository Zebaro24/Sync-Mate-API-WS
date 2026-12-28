import secrets
from typing import Annotated

from fastapi import Header

from app.config import settings
from app.modules.rezka.service import RezkaService, RezkaStream

_rezka_service = RezkaService()
_rezka_stream = RezkaStream()


def get_rezka_service() -> RezkaService:
    return _rezka_service


def get_rezka_stream() -> RezkaStream:
    return _rezka_stream


def may_use_account(x_api_token: Annotated[str | None, Header()] = None) -> bool:
    """Аккаунт Rezka принадлежит владельцу: аноним с улицы не должен получать через него ссылки."""
    expected = settings.REZKA_ACCOUNT_TOKEN
    if expected is None or not expected.get_secret_value() or x_api_token is None:
        return False
    return secrets.compare_digest(x_api_token.encode(), expected.get_secret_value().encode())
