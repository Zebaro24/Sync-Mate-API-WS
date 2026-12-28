"""Размеры видеофайлов: по ним клиент решает, пройдёт ли файл в его лимит."""

import asyncio
import re

import httpx

_TIMEOUT = httpx.Timeout(10.0)


async def _require_https(request: httpx.Request) -> None:
    # Срабатывает на каждом редиректе: ссылка не должна увести запрос во внутреннюю сеть.
    if request.url.scheme != "https":
        raise httpx.UnsupportedProtocol("Only https video links are allowed", request=request)


async def _size(client: httpx.AsyncClient, url: str) -> int | None:
    try:
        response = await client.head(url)
        response.raise_for_status()
        return int(response.headers["content-length"])
    except (httpx.HTTPError, KeyError, ValueError):
        return None


async def file_sizes(urls: list[str]) -> list[int | None]:
    async with httpx.AsyncClient(
        timeout=_TIMEOUT, follow_redirects=True, event_hooks={"request": [_require_https]}
    ) as client:
        return list(await asyncio.gather(*(_size(client, url) for url in urls)))


def quality_height(quality: str) -> int:
    match = re.match(r"\d+", quality)
    return int(match.group()) if match else 0
