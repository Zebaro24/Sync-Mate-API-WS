import logging
import re
from typing import List, cast

import httpx
from bs4 import BeautifulSoup

from app.config import settings
from app.modules.rezka._base import RezkaBase
from app.modules.rezka._cache import CARD_TTL, SHORT_TTL, TtlCache
from app.modules.rezka._decoder import StreamDecoder
from app.modules.rezka._files import file_sizes, quality_height
from app.modules.rezka._voices import parse_voices, split_key
from app.modules.rezka.errors import (
    RezkaBadResponse,
    RezkaBadUrl,
    RezkaError,
    RezkaPremiumOnly,
    RezkaUnavailable,
)
from app.modules.rezka.schemas import (
    EpisodeRef,
    EpisodesResponse,
    FilesResponse,
    InfoMovieResponse,
    MovieQuickSearchResponse,
    MovieResponse,
    MovieSearchResponse,
    QuickInfoMovieResponse,
    SeriesResponse,
    VideoFile,
    Voice,
)

logger = logging.getLogger(__name__)

# Извлечение числового ID сезона из текста ("Сезон 2", "Season 2", "2-й сезон" и т.п.).
_SEASON_NUMBER_RE = re.compile(r"\d+")
# Путь страницы тайтла: сам по себе либо в ссылке на любое зеркало, хоть посреди текста.
_TITLE_LINK_RE = re.compile(
    r"(?:^|https?://[^\s/?#@]*rezka[^\s/?#@]*)(/(?:[\w-]+/)*\d+-[\w-]+(?:\.html)?)(?=$|[\s?#/])", re.IGNORECASE
)
_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")


class RezkaService(RezkaBase):
    def __init__(self) -> None:
        self._cache = TtlCache()

    async def quick_search(self, movie_name: str) -> List[MovieQuickSearchResponse]:
        soup = await self.post("/engine/ajax/search.php", data={"q": movie_name})

        results = []
        for item in soup.select("li a"):
            title_elem = item.select_one("span.enty")
            href = str(item.get("href", ""))

            match = re.search(r"/(\d+)-", href)
            if match is None:
                # Иногда rezka подмешивает строки-разделители без id — пропускаем.
                continue

            results.append(
                MovieQuickSearchResponse(
                    id=int(match.group(1)),
                    title=self.get_text(title_elem) or "",
                    alter_title=self.get_text(title_elem.next_sibling if title_elem else None) or "",
                    url=href,
                    rating=self.get_text(item.select_one("i.hd-tooltip")),
                )
            )
        logger.debug("Rezka quick_search '%.80s' → %d result(s)", movie_name, len(results))
        return results

    async def quick_info_movie(self, movie_id: int) -> QuickInfoMovieResponse:
        soup = await self.post(
            "/engine/ajax/quick_content.php",
            data={"id": movie_id, "is_touch": 1},
        )

        bubble_texts = soup.select(".b-content__bubble_text")
        # Последний блок .b-content__bubble_text обычно содержит жанры, но он может
        # отсутствовать при отсутствии фильма — отдаём пустой список без падения.
        genres = [self.get_text(g) or "" for g in bubble_texts[-1].select("a")] if bubble_texts else []
        logger.debug("Rezka quick_info_movie id=%d → %d genre(s)", movie_id, len(genres))
        return QuickInfoMovieResponse(
            id=movie_id,
            category=self.get_text(soup.select_one("div.b-content__catlabel")) or "",
            title=self.get_text(soup.select_one("div.b-content__bubble_title")) or "",
            rating=self.get_text(soup.select_one("div.b-content__bubble_rating")),
            description=self.get_text(soup.select_one("div.b-content__bubble_text")) or "",
            genres=genres,
        )

    async def search(self, movie_name: str, limit: int = 0) -> List[MovieSearchResponse]:
        key = ("search", " ".join(movie_name.split()).casefold())
        results = await self._cache.get(key, SHORT_TTL, lambda: self._load_search(movie_name))
        return results[:limit] if limit > 0 else results

    async def _load_search(self, movie_name: str) -> List[MovieSearchResponse]:
        soup = await self.get(
            "/search/",
            params={"do": "search", "subaction": "search", "q": movie_name},
        )

        results = []
        for movie_elem in soup.select("div.b-content__inline_item"):
            inline_elem = movie_elem.select_one("div.b-content__inline_item-link")
            img_tag = movie_elem.select_one("img")
            results.append(
                MovieSearchResponse(
                    id=int(str(movie_elem["data-id"])),
                    title=self.get_text(inline_elem.select_one("a") if inline_elem else None) or "",
                    category=self.get_text(movie_elem.select_one("span.cat")) or "",
                    caption=self.get_text(inline_elem.select_one("div") if inline_elem else None) or "",
                    image=str(img_tag["src"]) if img_tag and img_tag.get("src") else "",
                    url=str(movie_elem.get("data-url", "")),
                )
            )
        logger.debug("Rezka search '%.80s' → %d result(s)", movie_name, len(results))
        return results

    @classmethod
    def _title_url(cls, link: str) -> str:
        """Ссылка с любого зеркала -> страница на настроенном сайте. Из присланного адреса берётся только путь,
        поэтому сервер никогда не ходит на чужой хост."""
        match = _TITLE_LINK_RE.search(link)
        if match is None:
            raise RezkaBadUrl()
        return str(cls.URL.join(match.group(1)))

    @staticmethod
    def _parse_facts(soup: BeautifulSoup) -> dict[str, str]:
        """Таблица под постером: «Страна», «Время», «Возраст» и т.д."""
        facts: dict[str, str] = {}
        for row in soup.select("table.b-post__info tr"):
            label, _, value = re.sub(r"\s+", " ", row.get_text(" ", strip=True)).partition(":")
            if value.strip():
                facts[label.strip().lower()] = value.strip().replace(" ,", ",").rstrip(".")
        return facts

    async def info_movie(self, movie_url: str) -> InfoMovieResponse:
        url = self._title_url(movie_url)
        return await self._cache.get(("card", url), CARD_TTL, lambda: self._load_card(url))

    async def _load_card(self, movie_url: str) -> InfoMovieResponse:
        soup = await self.get(movie_url)

        re_player_initializer = re.compile(r"sof\.tv\.(initCDNMoviesEvents|initCDNSeriesEvents)\((\d+),\s?(\d+),")
        scripts_text = " ".join(s.get_text() for s in soup.select("script"))
        player_matches = re_player_initializer.findall(scripts_text)

        if player_matches:
            content_type_raw, movie_id_str, translator_id_str = player_matches[0]
            content_type = "movie" if content_type_raw == "initCDNMoviesEvents" else "series"
            movie_id = int(movie_id_str)
            translate_id: int | None = int(translator_id_str)
        else:
            match = re.search(r"/(\d+)-", movie_url)
            if match is None:
                raise RezkaBadUrl()
            movie_id = int(match.group(1))
            content_type, translate_id = None, None

        rating: dict[str, str] = {}
        for site in ("imdb", "kp"):
            elem = soup.select_one(f"span.b-post__info_rates.{site}")
            if elem:
                text = self.get_text(elem.select_one("span"))
                if text is not None:
                    rating[site] = text

        genres = [text for g in soup.select('span[itemprop="genre"]') if (text := self.get_text(g)) is not None]

        voices = parse_voices(soup)
        translators: dict[int, str | None] = {}
        for voice in voices:
            translators.setdefault(voice.id, voice.name)
        if not translators and translate_id:
            translators[translate_id] = None
            voices = [
                Voice(key=str(translate_id), id=translate_id, name="По умолчанию", language="Русский", country="ru")
            ]

        facts = self._parse_facts(soup)
        year = _YEAR_RE.search(facts.get("дата выхода") or facts.get("год") or "")
        cover = soup.select_one(".b-sidecover img")

        return InfoMovieResponse(
            id=movie_id,
            title=self.get_text(soup.select_one("div.b-post__title")) or "",
            alter_title=self.get_text(soup.select_one("div.b-post__origtitle")) or "",
            category=self.get_text(soup.select_one("a.b-topnav__item-link.active_section")) or "",
            description=self.get_text(soup.select_one("div.b-post__description_text")) or "",
            rating=rating,
            genres=genres,
            url=movie_url,
            content_type=content_type,
            translators=translators,
            voices=voices,
            default_translator=translate_id if translate_id in translators else None,
            image=str(cover.get("src") or "") if cover else "",
            year=int(year.group()) if year else None,
            duration=facts.get("время"),
            country=facts.get("страна"),
            age=(facts.get("возраст") or "").split(" ")[0] or None,
            status=self.get_text(soup.select_one(".b-post__infolast")),
        )


class RezkaStream(RezkaBase):
    def __init__(self) -> None:
        self._cache = TtlCache()
        self._hosts = [httpx.URL(url.strip()) for url in settings.REZKA_STREAM_URLS.split(",") if url.strip()]

    async def _fetch_cdn(self, data: dict, need_url: bool = True) -> dict:
        """Спросить адреса по очереди; ответивший становится первым, чтобы не перебирать их каждый раз."""
        failure: RezkaError | None = None
        for host in list(self._hosts):
            try:
                response = await self._ask(host, data)
            except RezkaError as exc:
                logger.info("Rezka %s did not answer: %s", host.host, exc.detail)
                failure = failure or exc
                continue
            if str(response.get("premium_content") or "0") != "0":
                raise RezkaPremiumOnly()  # на всех адресах одно и то же: ссылка есть, но ведёт на заглушку
            if need_url and not response.get("url"):
                logger.info("Rezka %s keeps the video from this region", host.host)
                failure = RezkaUnavailable()  # объясняет больше, чем сбой соседнего адреса
                continue
            if self._hosts[0] != host:
                self._hosts.remove(host)
                self._hosts.insert(0, host)
            return response
        raise failure or RezkaUnavailable()

    async def _ask(self, host: httpx.URL, data: dict) -> dict:
        response = cast(dict, await self._request("POST", "/ajax/get_cdn_series/", data=data, is_json=True, base=host))
        if response.get("success") is False:
            raise RezkaBadResponse(f"Rezka refused the request: {response.get('message') or 'no reason given'}")
        return response

    @staticmethod
    def _decode_urls(response: dict) -> dict[str, str]:
        """Rezka отвечает success=true и url=false, когда видео закрыто для региона или гостя."""
        url_value = response.get("url")
        if not url_value:
            raise RezkaUnavailable()
        if not isinstance(url_value, str):
            raise RezkaBadResponse(f"url must be str, got {type(url_value).__name__}")
        try:
            urls = StreamDecoder.decode(url_value)
        except Exception as exc:
            raise RezkaBadResponse("Cannot decode the Rezka stream list") from exc
        if not urls:
            raise RezkaBadResponse("Rezka returned no playable mp4 streams")
        return urls

    async def get_movie_source(
        self,
        movie_id: int,
        translator_id: int,
        *,
        version: dict[str, int] | None = None,
    ) -> MovieResponse:
        data = {"id": movie_id, "translator_id": translator_id, **(version or {}), "action": "get_movie"}
        return MovieResponse(urls=self._decode_urls(await self._fetch_cdn(data)))

    async def get_episodes(self, title_id: int, voice: str) -> EpisodesResponse:
        """Сезоны и серии озвучки. Rezka отдаёт их и гостям, даже когда само видео закрыто."""
        translator_id, _ = split_key(voice)
        data = {"id": title_id, "translator_id": translator_id, "action": "get_episodes"}

        async def load() -> EpisodesResponse:
            return EpisodesResponse(seasons=self._parse_seasons(await self._fetch_cdn(data, need_url=False)))

        return await self._cache.get(("episodes", title_id, voice), SHORT_TTL, load)

    async def get_files(
        self,
        title_id: int,
        voice: str,
        season: int | None = None,
        episode: int | None = None,
        fresh: bool = False,
    ) -> FilesResponse:
        """Файлы фильма (без season/episode) или серии: качества, размеры и какая серия следующая."""
        translator_id, version = split_key(voice)

        async def load() -> FilesResponse:
            following = None
            if season is None or episode is None:
                urls = (await self.get_movie_source(title_id, translator_id, version=version)).urls
            else:
                source = await self.get_series_source(title_id, translator_id, season, episode)
                urls = source.urls
                following = self._next_episode(source.seasons, season, episode)
            qualities = sorted(urls, key=quality_height, reverse=True)
            sizes = await file_sizes([urls[quality] for quality in qualities])
            files = [VideoFile(quality=q, url=urls[q], size=size) for q, size in zip(qualities, sizes, strict=True)]
            return FilesResponse(files=files, next=following)

        key = ("files", title_id, voice, season, episode)
        if fresh:
            self._cache.drop(key)
        return await self._cache.get(key, SHORT_TTL, load)

    @staticmethod
    def _next_episode(seasons: dict[int, list[int]], season: int, episode: int) -> EpisodeRef | None:
        after = [(s, e) for s, episodes in seasons.items() for e in episodes if (s, e) > (season, episode)]
        return EpisodeRef(season=min(after)[0], episode=min(after)[1]) if after else None

    async def get_series_source(
        self,
        series_id: int,
        translator_id: int,
        season: int | None = None,
        episode: int | None = None,
    ) -> SeriesResponse:
        data: dict = {"id": series_id, "translator_id": translator_id, "action": "get_episodes"}
        if season is not None:
            data["season"] = season
        if episode is not None:
            data["episode"] = episode

        response = await self._fetch_cdn(data)
        urls = self._decode_urls(response)
        return SeriesResponse(seasons=self._parse_seasons(response), urls=urls)

    @staticmethod
    def _parse_seasons(response: dict) -> dict[int, list[int]]:
        season_elems = BeautifulSoup(str(response.get("seasons") or ""), "html.parser").select("li")
        seasons: dict[int, list[int]] = {}
        for elem in season_elems:
            sid_attr = elem.get("data-tab_id") or elem.get("data-season_id")
            if sid_attr is not None:
                seasons[int(str(sid_attr))] = []
                continue
            # Фолбэк: извлекаем число из текста, что устойчивее к смене локали.
            match = _SEASON_NUMBER_RE.search(elem.get_text())
            if match:
                seasons[int(match.group(0))] = []

        episode_elems = BeautifulSoup(str(response.get("episodes") or ""), "html.parser").select("li")
        for elem in episode_elems:
            season_id: int = int(str(elem["data-season_id"]))
            episode_id: int = int(str(elem["data-episode_id"]))
            seasons.setdefault(season_id, []).append(episode_id)
        return seasons
