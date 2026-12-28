import time
from collections.abc import Awaitable, Callable, Hashable
from typing import Any, TypeVar

T = TypeVar("T")

CARD_TTL = 6 * 60 * 60
SHORT_TTL = 10 * 60  # ссылки на видео протухают, серии выходят

_LIMIT = 1000


class TtlCache:
    """Память процесса: пролистывание карточек не должно каждый раз ходить на Rezka. Ошибки не кешируются."""

    def __init__(self, limit: int = _LIMIT) -> None:
        self._limit = limit
        self._items: dict[Hashable, tuple[float, Any]] = {}

    async def get(self, key: Hashable, ttl: float, load: Callable[[], Awaitable[T]]) -> T:
        now = time.monotonic()
        hit = self._items.get(key)
        if hit is not None and now < hit[0]:
            value: T = hit[1]
            return value
        value = await load()
        self._items.pop(key, None)
        if len(self._items) >= self._limit:
            del self._items[next(iter(self._items))]
        self._items[key] = (now + ttl, value)
        return value

    def drop(self, key: Hashable) -> None:
        self._items.pop(key, None)
