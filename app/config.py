import tomllib
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


def _project_version() -> str:
    """Версия живёт в одном месте — pyproject.toml, её же поднимает scripts/release.py."""
    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    return str(tomllib.loads(pyproject.read_text(encoding="utf-8"))["tool"]["poetry"]["version"])


class Settings(BaseSettings):
    app_name: str = "Sync-Mate-API-WS"
    description: str = (
        "SyncMate API WS is a REST and WebSocket service "
        "providing synchronized video playback control, "
        "metadata streams, and video sources retrieval "
        "from YouTube and Rezka.ag."
    )
    author: str = "Zebaro (zebaro.dev)"
    version: str = _project_version()

    debug: bool = False

    REQUIRED_DOWNLOAD_TIME: int = 15

    # Допуск (сек) при сравнении позиций воспроизведения — float не сравниваем на равенство.
    SYNC_TOLERANCE: float = 1.0

    # Сколько ждём готовности всех участников, прежде чем стартовать по уже готовым (сек).
    READY_TIMEOUT: float = 30.0

    REZKA_URL: str = "https://rezka.ag"

    # Аккаунт Rezka. Гостям в ряде регионов сайт не отдаёт видео ("url": false), вошедшим — отдаёт.
    REZKA_LOGIN: str | None = None
    REZKA_PASSWORD: SecretStr | None = None
    # Аккаунт используется только для запросов с этим токеном в X-Api-Token; без токена — все гости.
    REZKA_ACCOUNT_TOKEN: SecretStr | None = None

    PROXIES_LIST: list | str | None = None

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        if isinstance(self.PROXIES_LIST, str):
            self.PROXIES_LIST = [p.strip() for p in self.PROXIES_LIST.split(",")]


settings = Settings()
