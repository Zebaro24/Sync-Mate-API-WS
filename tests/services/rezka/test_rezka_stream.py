from unittest.mock import AsyncMock

import httpx
import pytest

from app.modules.rezka._decoder import StreamDecoder
from app.modules.rezka._files import file_sizes
from app.modules.rezka.errors import RezkaBadResponse, RezkaNetworkError, RezkaPremiumOnly, RezkaUnavailable
from app.modules.rezka.schemas import MovieResponse, SeriesResponse
from app.modules.rezka.service import RezkaStream


@pytest.fixture
def service():
    return RezkaStream()


@pytest.mark.asyncio
async def test_get_movie_source_decodes(service, mocker):
    fake_decoded = {"720p": "url1.mp4", "1080p": "url2.mp4"}

    mocker.patch.object(StreamDecoder, "decode", return_value=fake_decoded)

    response_dict = {"url": "fake_base64"}
    mocker.patch.object(service, "_request", AsyncMock(return_value=response_dict))

    result = await service.get_movie_source(123, 456)
    assert isinstance(result, MovieResponse)
    assert result.urls == fake_decoded


@pytest.mark.asyncio
async def test_get_series_source_decodes(service, mocker):
    fake_decoded = {"720p": "url1.mp4", "1080p": "url2.mp4"}
    mocker.patch.object(StreamDecoder, "decode", return_value=fake_decoded)

    response_dict = {
        "url": "fake_base64",
        "seasons": "<li>Season 1</li><li>Season 2</li>",
        "episodes": (
            '<li data-season_id="1" data-episode_id="1"></li>'
            '<li data-season_id="1" data-episode_id="2"></li>'
            '<li data-season_id="2" data-episode_id="1"></li>'
        ),
    }
    mocker.patch.object(service, "_request", AsyncMock(return_value=response_dict))

    result = await service.get_series_source(123, 456)
    assert isinstance(result, SeriesResponse)
    assert result.urls == fake_decoded
    assert result.seasons == {1: [1, 2], 2: [1]}


@pytest.mark.asyncio
async def test_get_series_source_with_localized_season_names(service, mocker):
    """Парсер должен находить номер сезона даже если текст не 'Season X'."""
    mocker.patch.object(StreamDecoder, "decode", return_value={"720p": "url.mp4"})

    response_dict = {
        "url": "x",
        "seasons": "<li>Сезон 1</li><li>Сезон 2</li>",
        "episodes": '<li data-season_id="1" data-episode_id="1"></li>',
    }
    mocker.patch.object(service, "_request", AsyncMock(return_value=response_dict))

    result = await service.get_series_source(123, 456)
    assert 1 in result.seasons
    assert 2 in result.seasons


@pytest.mark.asyncio
async def test_region_block_is_reported_as_unavailable(service, mocker):
    """success=true + url=false — видео закрыто для региона/гостя, а не ошибка декодера."""
    blocked = {"success": True, "url": False, "seasons": "", "episodes": ""}
    mocker.patch.object(service, "_request", AsyncMock(return_value=blocked))

    with pytest.raises(RezkaUnavailable) as movie:
        await service.get_movie_source(981, 56)
    with pytest.raises(RezkaUnavailable):
        await service.get_series_source(646, 1)
    assert movie.value.status_code == 451


@pytest.mark.asyncio
async def test_refused_request_keeps_rezka_message(service, mocker):
    mocker.patch.object(service, "_request", AsyncMock(return_value={"success": False, "message": "expired"}))

    with pytest.raises(RezkaBadResponse) as excinfo:
        await service.get_movie_source(981, 56)
    assert "expired" in excinfo.value.detail


@pytest.mark.asyncio
async def test_episodes_are_listed_even_when_video_is_blocked(service, mocker):
    response = {
        "success": True,
        "url": False,
        "seasons": '<li data-tab_id="1">Сезон 1</li>',
        "episodes": '<li data-season_id="1" data-episode_id="1"></li><li data-season_id="1" data-episode_id="2"></li>',
    }
    mocker.patch.object(service, "_request", AsyncMock(return_value=response))
    assert (await service.get_episodes(646, "1")).seasons == {1: [1, 2]}


@pytest.mark.asyncio
async def test_files_carry_sizes_best_first_and_the_next_episode(service, mocker):
    mocker.patch.object(StreamDecoder, "decode", return_value={"360p": "a", "1080p": "b"})
    sizes = mocker.patch("app.modules.rezka.service.file_sizes", AsyncMock(return_value=[900, None]))
    response = {
        "url": "x",
        "seasons": '<li data-tab_id="1"></li><li data-tab_id="2"></li>',
        "episodes": '<li data-season_id="1" data-episode_id="9"></li><li data-season_id="2" data-episode_id="1"></li>',
    }
    request = mocker.patch.object(service, "_request", AsyncMock(return_value=response))

    result = await service.get_files(646, "1", 1, 9)
    assert [(f.quality, f.url, f.size) for f in result.files] == [("1080p", "b", 900), ("360p", "a", None)]
    assert result.next is not None and (result.next.season, result.next.episode) == (2, 1)
    sizes.assert_awaited_once_with(["b", "a"])

    await service.get_files(646, "1", 1, 9)
    assert request.await_count == 1
    await service.get_files(646, "1", 1, 9, fresh=True)
    assert request.await_count == 2
    assert (await service.get_files(646, "1", 2, 1)).next is None


@pytest.mark.asyncio
async def test_sizes_survive_a_silent_cdn_and_refuse_plain_http(monkeypatch):
    seen = []

    def cdn(request):
        seen.append(str(request.url))
        if "redirect" in request.url.path:
            return httpx.Response(302, headers={"location": "http://192.168.0.1/x"})
        return (
            httpx.Response(200, headers={"content-length": "42"}) if "ok" in request.url.path else httpx.Response(404)
        )

    real = httpx.AsyncClient
    monkeypatch.setattr(
        "app.modules.rezka._files.httpx.AsyncClient", lambda **kw: real(transport=httpx.MockTransport(cdn), **kw)
    )
    urls = ["https://cdn.test/ok", "https://cdn.test/gone", "https://cdn.test/redirect", "http://cdn.test/ok"]
    assert await file_sizes(urls) == [42, None, None, None]
    assert not any(url.startswith("http://") for url in seen)


@pytest.mark.asyncio
async def test_version_of_a_movie_goes_to_the_site(service, mocker):
    mocker.patch.object(StreamDecoder, "decode", return_value={"720p": "a"})
    mocker.patch("app.modules.rezka.service.file_sizes", AsyncMock(return_value=[1]))
    request = mocker.patch.object(service, "_request", AsyncMock(return_value={"success": True, "url": "x"}))
    await service.get_files(981, "80d")
    data = request.await_args.kwargs["data"]
    assert (data["translator_id"], data["is_director"], data["is_camrip"], data["is_ads"]) == (80, 1, 0, 0)


@pytest.mark.asyncio
async def test_premium_voice_is_named_as_such(service, mocker):
    mocker.patch.object(
        service, "_request", AsyncMock(return_value={"success": True, "url": False, "premium_content": 1})
    )
    with pytest.raises(RezkaPremiumOnly):
        await service.get_files(1, "2")


@pytest.mark.asyncio
async def test_next_address_is_tried_and_the_working_one_is_remembered(service, mocker):
    service._hosts = [httpx.URL(f"https://{name}.test") for name in ("down", "blocked", "works", "spare")]
    asked = []

    async def request(method, url, *, data, is_json, base):
        asked.append(base.host.partition(".")[0])
        if base.host == "down.test":
            raise RezkaNetworkError()
        return {"success": True, "url": "[720p]https://cdn.test/a.mp4" if base.host == "works.test" else False}

    mocker.patch.object(service, "_request", request)
    assert (await service.get_movie_source(981, 56)).urls == {"720p": "https://cdn.test/a.mp4"}
    await service.get_movie_source(982, 56)
    assert asked == ["down", "blocked", "works", "works"]


@pytest.mark.asyncio
async def test_region_block_outweighs_a_dead_address(service, mocker):
    service._hosts = [httpx.URL("https://a.test"), httpx.URL("https://b.test")]
    for order in ([{"success": True, "url": False}, RezkaNetworkError()], [RezkaNetworkError(), {"url": False}]):
        mocker.patch.object(service, "_request", AsyncMock(side_effect=order))
        with pytest.raises(RezkaUnavailable):
            await service.get_movie_source(1, 2)
    mocker.patch.object(service, "_request", AsyncMock(side_effect=RezkaNetworkError()))
    with pytest.raises(RezkaNetworkError):
        await service.get_movie_source(1, 2)


@pytest.mark.asyncio
async def test_address_cannot_redirect_the_server_elsewhere(service, monkeypatch):
    seen = []

    def site(request):
        seen.append(request.url.host)
        if request.url.host == "evil.test":
            return httpx.Response(307, headers={"location": "http://127.0.0.1/admin"})
        return httpx.Response(200, json={"success": True, "url": "[720p]https://cdn.test/a.mp4"})

    real = httpx.AsyncClient
    monkeypatch.setattr(
        "app.modules.rezka._base.httpx.AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(site), follow_redirects=kw["follow_redirects"]),
    )
    service._hosts = [httpx.URL("https://evil.test"), httpx.URL("https://good.test")]
    assert (await service.get_movie_source(1, 2)).urls == {"720p": "https://cdn.test/a.mp4"}
    assert seen == ["evil.test", "good.test"]
