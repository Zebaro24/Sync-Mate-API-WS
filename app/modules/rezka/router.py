from typing import Annotated, List

from fastapi import APIRouter, Depends, HTTPException, Query

from app.modules.rezka.dependencies import get_rezka_service, get_rezka_stream, may_use_account
from app.modules.rezka.schemas import (
    EpisodesResponse,
    FilesResponse,
    InfoMovieResponse,
    MovieQuickSearchResponse,
    MovieResponse,
    MovieSearchResponse,
    QuickInfoMovieResponse,
    SeriesResponse,
)
from app.modules.rezka.service import RezkaService, RezkaStream

router = APIRouter(tags=["Rezka"])

VoiceKey = Annotated[str, Query(pattern=r"^\d{1,9}c?a?d?$")]


@router.get("/quick_search", response_model=List[MovieQuickSearchResponse], tags=["Search"])
async def quick_search(
    movie_title: str,
    service: RezkaService = Depends(get_rezka_service),
) -> List[MovieQuickSearchResponse]:
    return await service.quick_search(movie_title)


@router.get("/search", response_model=List[MovieSearchResponse], tags=["Search"])
async def search(
    movie_title: str,
    limit: int = 0,
    service: RezkaService = Depends(get_rezka_service),
) -> List[MovieSearchResponse]:
    return await service.search(movie_title, limit)


@router.get("/quick_info_movie", response_model=QuickInfoMovieResponse, tags=["Info"])
async def quick_info_movie(
    movie_id: int,
    service: RezkaService = Depends(get_rezka_service),
) -> QuickInfoMovieResponse:
    return await service.quick_info_movie(movie_id)


@router.get("/info_movie", response_model=InfoMovieResponse, tags=["Info"])
async def info_movie(
    movie_url: Annotated[str, Query(max_length=2048)],
    service: RezkaService = Depends(get_rezka_service),
) -> InfoMovieResponse:
    return await service.info_movie(movie_url)


@router.get("/movie_source", response_model=MovieResponse, tags=["Stream"])
async def movie_source(
    movie_id: int,
    translator_id: int,
    use_account: bool = Depends(may_use_account),
    stream: RezkaStream = Depends(get_rezka_stream),
) -> MovieResponse:
    return await stream.get_movie_source(movie_id, translator_id, use_account=use_account)


@router.get("/series_source", response_model=SeriesResponse, tags=["Stream"])
async def series_source(
    series_id: int,
    translator_id: int,
    season: int | None = None,
    episode: int | None = None,
    use_account: bool = Depends(may_use_account),
    stream: RezkaStream = Depends(get_rezka_stream),
) -> SeriesResponse:
    return await stream.get_series_source(series_id, translator_id, season, episode, use_account=use_account)


@router.get("/episodes", response_model=EpisodesResponse, tags=["Info"])
async def episodes(
    title_id: int,
    voice: VoiceKey,
    stream: RezkaStream = Depends(get_rezka_stream),
) -> EpisodesResponse:
    return await stream.get_episodes(title_id, voice)


@router.get("/files", response_model=FilesResponse, tags=["Stream"])
async def files(
    title_id: int,
    voice: VoiceKey,
    season: Annotated[int | None, Query(ge=0)] = None,
    episode: Annotated[int | None, Query(ge=0)] = None,
    fresh: bool = False,
    use_account: bool = Depends(may_use_account),
    stream: RezkaStream = Depends(get_rezka_stream),
) -> FilesResponse:
    if (season is None) != (episode is None):
        raise HTTPException(status_code=422, detail="season and episode go together")
    return await stream.get_files(title_id, voice, season, episode, use_account=use_account, fresh=fresh)
