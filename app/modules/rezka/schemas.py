from typing import Dict, List, Optional

from pydantic import BaseModel


class MovieQuickSearchResponse(BaseModel):
    id: int
    title: str
    alter_title: str
    rating: Optional[str]
    url: str


class QuickInfoMovieResponse(BaseModel):
    id: int
    title: str
    category: str
    description: str
    genres: List[str]
    rating: Optional[str]


class MovieSearchResponse(BaseModel):
    id: int
    title: str
    category: str
    caption: str
    image: str
    url: str


class Voice(BaseModel):
    """Озвучка. `key` ждут /files и /episodes: id и версия фильма (c — экранка, a — с рекламой, d — режиссёрская)."""

    key: str
    id: int
    name: str
    language: str
    country: str  # код флага: ru, ua, … ; пусто у оригинала
    premium: bool = False


class InfoMovieResponse(BaseModel):
    id: int
    title: str
    alter_title: Optional[str]
    category: str
    description: str
    genres: List[str]
    rating: Optional[Dict[str, str]]
    url: str
    content_type: Optional[str]
    translators: Dict[int, str | None]
    voices: List[Voice] = []
    default_translator: Optional[int] = None
    image: str = ""
    year: Optional[int] = None
    duration: Optional[str] = None
    country: Optional[str] = None
    age: Optional[str] = None
    status: Optional[str] = None


class MovieResponse(BaseModel):
    urls: Dict[str, str]


class EpisodesResponse(BaseModel):
    seasons: Dict[int, List[int]]


class EpisodeRef(BaseModel):
    season: int
    episode: int


class VideoFile(BaseModel):
    quality: str
    url: str
    size: Optional[int]


class FilesResponse(BaseModel):
    """Видеофайлы одного фильма или серии, лучшее качество первым."""

    files: List[VideoFile]
    next: Optional[EpisodeRef] = None


class SeriesResponse(BaseModel):
    seasons: Dict[int, List[int]]
    urls: Dict[str, str]
