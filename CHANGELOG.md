# Changelog

## v0.4.0 — 2026-12-28

### Added

- Every voice comes with its language, flag, Premium mark and version: a director's cut is a voice of its own.

### Changed

- `GET /api/rezka/files` and `/episodes` take `title_id` and `voice` — a key from `voices` in `info_movie`.

### Fixed

- Video links work without an account: `rezka.ag` hides them from guests in some countries, other addresses of the
  site do not. They are asked in turn, and the one that answers is remembered.
- The list of links is read in its present, plain form; Premium teasers of a few megabytes are left out.

### Removed

- The Rezka account and the API token: `REZKA_LOGIN`, `REZKA_PASSWORD`, `REZKA_ACCOUNT_TOKEN`.

## v0.3.1 — 2026-12-28

### Fixed

- An endless link is refused at once instead of keeping the server busy.

The first version deployed since v0.2.6: everything under v0.3.0 arrives with it.

## v0.3.0 — 2026-12-28

### Added

- Video for a Rezka account: guests get no links in some regions, so the server signs in with its own account.
  Only requests with the API token use it; everyone else stays a guest.
- `GET /api/rezka/files`: every quality of a movie or an episode with its size, and which episode comes next.
- `GET /api/rezka/episodes`: seasons and episodes even where the video itself is blocked.
- `info_movie` returns the poster, year, duration, country, age, status and default voice, and accepts a link
  from any Rezka mirror.
- `GET /health` with the version.

### Changed

- Search, cards, episodes and files are cached for a while: repeated requests answer at once.
- Errors say what happened: 451 for a blocked video, 502 when Rezka is down or answers nonsense, 422 for a bad link.
- Deployed by the shared pipeline: a failed health check brings the previous version back.

### Fixed

- Quality labels that Rezka wraps in HTML are read.

## v0.2.6 — 2026-06-28

- _describe what shipped_

## v0.2.5 — 2026-06-28

- _describe what shipped_

## v0.2.4 — 2026-06-27

- Прицельные DEBUG-логи на швах WS/комнаты/Rezka (`ws/router`, `handler`, `models`, декод/запросы) для диагностики рассинхрона — включаются `DEBUG=true`, в проде по умолчанию выключены
- Снимок готовности в `check_is_loaded` под `isEnabledFor(DEBUG)` (без затрат на проде); секреты (прокси, токены, тела сообщений) не логируются

## v0.2.3 — 2026-06-27

- Выход «тормозящего» участника пересчитывает готовность (`remove_user`) — остальные не замерзают навсегда
- Таймаут гейта готовности (`READY_TIMEOUT`) — один медленный клиент не блокирует комнату; в статус уходит «кого ждём»
- `set_video` обнуляет буферы участников — нет ложной готовности при смене ролика
- Рассылка seek отстающим вынесена из-под `asyncio.Lock` — медленный пир не сериализует всю комнату
- Защита от двойного `play` (атомарная проверка состояния)

## v0.2.2 — 2026-06-27

- Сравнение позиций синхронизации с допуском (`SYNC_TOLERANCE`) — нет вечного seek-цикла на дробной позиции
- Поздний участник пересинхронизируется (`add_user` сбрасывает готовность)
- Учёт длины ролика (`duration`) — концовка фильма больше не залипает
- Безопасный парсинг времени (NaN/Inf/строка/минус → 0) — кривой клиент не морозит комнату
- Изоляция сбоев рассылки (`return_exceptions`) — мёртвый сокет не роняет здоровых
- Валидация `video_url` (только `https://rezka.ag/`) в set_video / create / update / redirect

