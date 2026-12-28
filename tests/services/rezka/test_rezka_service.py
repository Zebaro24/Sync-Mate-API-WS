from unittest.mock import AsyncMock

import pytest
from bs4 import BeautifulSoup

from app.modules.rezka.errors import RezkaBadUrl, RezkaNetworkError
from app.modules.rezka.service import RezkaService

HTML_QUICK_SEARCH = """
<ul>
    <li><a href="/12345-rik.html">
        <span class="enty">Рик и Морти</span> (Rick and Morty)
        <i class="hd-tooltip">9.5</i>
    </a></li>
</ul>
"""

HTML_QUICK_INFO = """
<div class="b-content__catlabel">Cartoon</div>
<div class="b-content__bubble_title">Рик и Морти</div>
<div class="b-content__bubble_rating">9.8</div>
<div class="b-content__bubble_text">Описание сериала</div>
<div class="b-content__bubble_text">
    <a>Комедия</a>
    <a>Фантастика</a>
</div>
"""

HTML_SEARCH = """
<div class="b-content__inline_item" data-id="777" data-url="https://rezka.ag/cartoons/777.html">
  <div class="b-content__inline_item-link">
    <a>Рик и Морти</a>
    <div>Описание</div>
  </div>
  <span class="cat">Мультфильм</span>
  <img src="poster.jpg"/>
</div>
"""

HTML_INFO = """
<div class="b-post__title">Рик и Морти</div>
<div class="b-post__origtitle">Rick and Morty</div>
<a class="b-topnav__item-link active_section">Cartoon</a>
<div class="b-post__description_text">Описание сериала</div>
<script>sof.tv.initCDNMoviesEvents(12345, 678, 'abc')</script>
<span class="b-post__info_rates imdb"><span>9.0</span></span>
<span class="b-post__info_rates kp"><span>8.9</span></span>
<span itemprop="genre">Фантастика</span>
<span itemprop="genre">Комедия</span>
<li class="b-translator__item" data-translator_id="1">Озвучка 1</li>
<li class="b-translator__item" data-translator_id="678">Озвучка 2</li>
<div class="b-sidecover"><a><img src="https://static.example/poster.jpg"/></a></div>
<div class="b-post__infolast">Завершен (все серии)</div>
<table class="b-post__info">
  <tr><td><h2>Дата выхода</h2>:</td><td>2 декабря <a>2013 года</a></td></tr>
  <tr><td><h2>Страна</h2>:</td><td><a>США</a>, <a>Канада</a></td></tr>
  <tr><td><h2>Возраст</h2>:</td><td>18+ только для взрослых</td></tr>
  <tr><td><h2>Время</h2>:</td><td>22 мин.</td></tr>
</table>
"""


@pytest.fixture
def service():
    return RezkaService()


@pytest.mark.asyncio
async def test_quick_search_parses_correctly(service, mocker):
    soup = BeautifulSoup(HTML_QUICK_SEARCH, "html.parser")
    mocker.patch.object(service, "post", AsyncMock(return_value=soup))

    result = await service.quick_search("рик")
    assert len(result) == 1
    item = result[0]
    assert item.id == 12345
    assert item.title == "Рик и Морти"
    assert item.alter_title == "(Rick and Morty)"
    assert item.rating == "9.5"
    assert item.url == "/12345-rik.html"


@pytest.mark.asyncio
async def test_quick_search_skips_items_without_id(service, mocker):
    """Элементы без числового id в href не должны ронять весь поиск."""
    soup = BeautifulSoup(
        '<ul><li><a href="/bad-url.html"><span class="enty">X</span></a></li></ul>',
        "html.parser",
    )
    mocker.patch.object(service, "post", AsyncMock(return_value=soup))
    result = await service.quick_search("x")
    assert result == []


@pytest.mark.asyncio
async def test_quick_info_movie_parses_correctly(service, mocker):
    soup = BeautifulSoup(HTML_QUICK_INFO, "html.parser")
    mocker.patch.object(service, "post", AsyncMock(return_value=soup))

    info = await service.quick_info_movie(1)
    assert info.id == 1
    assert info.title == "Рик и Морти"
    assert "Комедия" in info.genres
    assert info.rating == "9.8"


@pytest.mark.asyncio
async def test_quick_info_movie_handles_empty_response(service, mocker):
    """Пустой HTML не должен ронять метод IndexError'ом."""
    soup = BeautifulSoup("", "html.parser")
    mocker.patch.object(service, "post", AsyncMock(return_value=soup))

    info = await service.quick_info_movie(1)
    assert info.genres == []


@pytest.mark.asyncio
async def test_search_parses_results(service, mocker):
    soup = BeautifulSoup(HTML_SEARCH, "html.parser")
    mocker.patch.object(service, "get", AsyncMock(return_value=soup))

    results = await service.search("рик")
    assert len(results) == 1
    item = results[0]
    assert item.id == 777
    assert item.title == "Рик и Морти"
    assert item.category == "Мультфильм"
    assert item.caption == "Описание"
    assert item.image == "poster.jpg"
    assert item.url.startswith("https://rezka.ag")


@pytest.mark.asyncio
async def test_info_movie_parses_all_fields(service, mocker):
    soup = BeautifulSoup(HTML_INFO, "html.parser")
    mocker.patch.object(service, "get", AsyncMock(return_value=soup))

    info = await service.info_movie("https://rezka.ag/cartoons/12345-rik.html")
    assert info.id == 12345
    assert info.title == "Рик и Морти"
    assert info.alter_title == "Rick and Morty"
    assert info.category == "Cartoon"
    assert "Фантастика" in info.genres
    assert info.rating["imdb"] == "9.0"
    assert info.translators[1] == "Озвучка 1"
    assert info.content_type == "movie"


@pytest.mark.asyncio
async def test_info_movie_parses_card_facts(service, mocker):
    mocker.patch.object(service, "get", AsyncMock(return_value=BeautifulSoup(HTML_INFO, "html.parser")))

    info = await service.info_movie("https://rezka.ag/cartoons/12345-rik.html")
    assert (info.year, info.duration, info.country, info.age) == (2013, "22 мин", "США, Канада", "18+")
    assert info.image == "https://static.example/poster.jpg"
    assert info.status == "Завершен (все серии)"
    assert info.default_translator == 678


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "link",
    [
        "/series/x/12345-rik.html",
        "https://rezka.ag/series/x/12345-rik.html",
        "http://hdrezka-mirror.example/series/x/12345-rik.html?t=1#c",
        "смотри https://hdrezka.ac/series/x/12345-rik.html вот",
        "https://rezka.internal:8443/series/x/12345-rik.html",
    ],
)
async def test_any_mirror_opens_the_configured_site(service, mocker, link):
    get = mocker.patch.object(service, "get", AsyncMock(return_value=BeautifulSoup(HTML_INFO, "html.parser")))
    info = await service.info_movie(link)
    get.assert_awaited_once_with("https://rezka.ag/series/x/12345-rik.html")
    assert info.url == "https://rezka.ag/series/x/12345-rik.html"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "link",
    [
        "http://127.0.0.1:8000/1-a.html",
        "https://evil.test/1-a.html",
        "//evil.test/1-a.html",
        "https://rezka.ag@evil.test/1-a.html",
        "https://rezka.ag/films/",
        "матрица",
    ],
)
async def test_info_movie_refuses_other_links(service, mocker, link):
    get = mocker.patch.object(service, "get", AsyncMock())
    with pytest.raises(RezkaBadUrl):
        await service.info_movie(link)
    get.assert_not_awaited()


@pytest.mark.asyncio
async def test_card_and_search_are_cached_but_errors_are_not(service, mocker):
    card = BeautifulSoup(HTML_INFO, "html.parser")
    get = mocker.patch.object(service, "get", AsyncMock(side_effect=[RezkaNetworkError(), card]))
    with pytest.raises(RezkaNetworkError):
        await service.info_movie("/12345-rik.html")
    first = await service.info_movie("/12345-rik.html")
    assert await service.info_movie("https://hdrezka.ac/12345-rik.html") == first
    assert get.await_count == 2

    get = mocker.patch.object(service, "get", AsyncMock(return_value=BeautifulSoup(HTML_SEARCH * 3, "html.parser")))
    assert len(await service.search("Рик", 2)) == 2
    assert len(await service.search(" рик ")) == 3
    get.assert_awaited_once()


@pytest.mark.asyncio
async def test_voices_keep_language_version_and_premium(service, mocker):
    html = """
    <a class="b-translator__item b-prem_translator" data-translator_id="586" data-director="0">Дубляж</a>
    <a class="b-translator__item" data-translator_id="80" data-director="0">Гоблин</a>
    <a class="b-translator__item" data-translator_id="80" data-director="1">Гоблин <span>(реж. версия)</span></a>
    <li class="b-translator__item" data-translator_id="376">HDrezka Studio
        <img title="Украинский" src="https://static.example/i/flags/ua.png"/></li>
    <li class="b-translator__item" data-translator_id="238">Оригинал (+субтитры)</li>
    """
    mocker.patch.object(service, "get", AsyncMock(return_value=BeautifulSoup(html, "html.parser")))
    info = await service.info_movie("/1-x.html")
    assert [(v.key, v.name, v.language, v.country, v.premium) for v in info.voices] == [
        ("586", "Дубляж", "Русский", "ru", True),
        ("80", "Гоблин", "Русский", "ru", False),
        ("80d", "Гоблин (реж. версия)", "Русский", "ru", False),
        ("376", "HDrezka Studio", "Украинский", "ua", False),
        ("238", "Оригинал (+субтитры)", "Оригинал", "", False),
    ]
    assert info.translators == {586: "Дубляж", 80: "Гоблин", 376: "HDrezka Studio", 238: "Оригинал (+субтитры)"}
