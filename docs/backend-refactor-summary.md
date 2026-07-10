# Backend refactor/review-fix: что было сделано

## Контекст и границы

Исходное ТЗ было про MVP файлообменника: загрузка файлов, проверка на
подозрительный контент и алерты. Основная задача - отрефакторить backend без
поломки бизнес-логики; дополнительные пункты - оптимизация backend и
разделение frontend на слои.

Этот документ описывает backend-часть работы. Общий fullstack-отчет по
backend и frontend находится в [fullstack-refactor-summary.md](fullstack-refactor-summary.md).
Фокус этого файла: backend architecture, надежность обработки файлов,
хранение, безопасность, миграции, runtime и проверки качества.

## Backend архитектура по слоям

Backend разложен по зонам ответственности:

- `src/api` - FastAPI routes, Bearer auth dependency и адаптация domain errors в
  HTTP responses.
- `src/core` - настройки приложения и подключение к БД.
- `src/domain` - чистые доменные правила обработки файла: scan, metadata
  enrichment rules, terminal alert decisions, доменные ошибки, пагинация и
  статусы processing jobs.
- `src/repositories` - доступ к данным через SQLAlchemy.
- `src/services` - application use cases: загрузка, список, получение,
  обновление, удаление, download path, unit of work и orchestration
  processing pipeline.
- `src/storage` - работа с файловым хранилищем, atomic writes, MIME sniffing и
  path guard.
- `src/workers` - Celery app, dispatch и task entrypoints.
- `src/transport` - HTTP-ориентированная трансляция ошибок.

Публичные backend entrypoints живут в API/router и worker modules; legacy
facade modules удалены после миграции imports и Celery task names.

## Reliability и Celery durable processing

- После upload создается запись файла и durable job в таблице
  `processing_jobs`; публикация Celery task идет после записи в БД.
- Если publish в broker не прошел, job остается в `pending`, поэтому загрузка
  не теряется из-за временной проблемы Redis/Celery.
- `backend-scheduler` запускает Celery beat. Beat регулярно публикует задачу
  восстановления, которая выбирает runnable `pending`/retryable `failed` jobs и
  повторно запускает обработку.
- Jobs имеют статусы `pending`, `processing`, `succeeded`, `failed`, счетчик
  `attempts`, `max_attempts`, timestamps и `last_error`.
- Worker использует `acks_late`, `reject_on_worker_lost`, retry/backoff для
  transient errors.
- Terminal alerts сделаны идемпотентными: для финального результата файла
  используется `dedupe_key` вида `file-processing-terminal:<file_id>`, а БД
  защищает это partial unique index.

## Upload и storage optimization

- Upload пишется streaming-ом чанками по 1 MB, без чтения всего файла в память.
- Размер контролируется во время stream через `UPLOAD_MAX_BYTES`; отдельный
  `UPLOAD_MAX_REQUEST_BYTES` рано отсекает слишком большой request по
  `Content-Length`.
- Запись файла atomic: данные сначала попадают во временный файл в storage dir,
  затем выполняется replace в итоговое имя. При ошибке временный файл
  удаляется.
- Если запись в БД не удалась после сохранения файла, сохраненный файл
  очищается.
- Metadata extraction работает чанками по 64 KB: текст считается через
  incremental UTF-8 decoder, PDF page marker scan не загружает весь файл в
  память.
- Dev storage вынесен в named volume `backend-storage-volume` и монтируется в
  `/var/lib/sputnik/files`, отдельно от bind-mounted `/backend`. Это убирает
  пользовательские файлы из зоны `uvicorn --reload`.

## Security hardening

- Business endpoints закрыты feature-gated Bearer auth. В dev auth выключен
  через `API_AUTH_ENABLED=false`; при включении требуется `API_AUTH_TOKEN`, без
  него приложение не стартует.
- Token comparison выполняется через constant-time compare.
- В compose API, frontend и Postgres опубликованы только на loopback; Redis на
  host не публикуется.
- Добавлены upload caps: ранний cap по request size и cap фактического stream.
- Все responses получают `X-Content-Type-Options: nosniff`, включая 413 на
  слишком большой upload request.
- File storage проверяет путь через `resolve` и `relative_to`, чтобы
  `stored_name` не мог вывести чтение/удаление за пределы storage dir.
- Scan details ограничены безопасными бизнес-причинами: подозрительное
  расширение, размер больше 10 MB, mismatch PDF extension/MIME. Внутренние
  ошибки processing не отдаются как полный traceback; публичная ошибка
  нормализуется, `last_error` в job ограничен длиной.
- Dependency audit добавлен в набор quality gates через `pip-audit`.

## DB, migrations и модели

- Добавлена таблица `processing_jobs` с foreign key на `files`, уникальностью
  `(file_id, job_type)`, статусами, attempt accounting, timestamps и индексом
  для выборки runnable jobs по `status`/`available_at`.
- Для `files` закреплены CHECK constraints: неотрицательный `size`, допустимые
  `processing_status`, допустимые nullable `scan_status`.
- Для `alerts` закреплен CHECK по `level`.
- Миграция использует dirty-data-safe стратегию для CHECK constraints:
  constraints добавляются `NOT VALID`, затем существующие грязные значения
  приводятся к безопасным defaults, после этого constraints валидируются.
- `alerts.dedupe_key` защищен partial unique index только для non-null значений,
  поэтому обычные ручные alerts без dedupe key не конфликтуют.
- `alerts` и `processing_jobs` удаляются каскадно при удалении файла.
- Добавлены индексы по `files.created_at`, `alerts.file_id`,
  `alerts.created_at`, `processing_jobs.file_id`,
  `processing_jobs.status/available_at`.

## DevOps и runtime

- Infrastructure images закреплены: `postgres:17`, `redis:7.4`,
  `ghcr.io/astral-sh/uv:0.11.26`; backend base image - `python:3.14-slim`.
- Для Postgres и Redis добавлены healthchecks.
- Миграции вынесены в отдельный one-shot service `backend-migrate`.
- `backend`, `backend-worker` и `backend-scheduler` стартуют после успешных
  healthchecks и завершения `backend-migrate`.
- Добавлен `backend-scheduler` для Celery beat и recovery of pending processing
  jobs.
- Dockerfile копирует `alembic.ini` и `migrations`, поэтому image пригоден для
  запуска миграций без bind mount.
- Dev files storage вынесен в отдельный Docker volume
  `backend-storage-volume`.

## Tooling и quality gates

Практический набор проверок для backend:

```bash
cd backend
uv lock --check
uv run pytest
uv run pytest --cov=src --cov-report=term-missing
uv run ruff check .
uv run mypy
uv export --locked --no-dev --format requirements-txt --output-file /tmp/sputnik-backend-requirements.txt && uvx pip-audit -r /tmp/sputnik-backend-requirements.txt --no-deps --disable-pip
```

Из корня репозитория coverage gate запускается командой:

```bash
uv run --project backend pytest backend/tests --cov=backend/src --cov-report=term-missing
```

Runtime smoke для Docker:

```bash
docker compose -f docker-compose.dev.yml up --build
```

После старта стоит проверить, что `backend-migrate` завершился успешно,
`backend`, `backend-worker`, `backend-scheduler`, Postgres и Redis поднялись, а
`http://127.0.0.1:8000/docs` открывается.

## Совместимость и tradeoffs

- Auth намеренно выключен по умолчанию для dev-совместимости. Для
  shared/staging/prod его нужно включать env-переменными.
- Файлы больше 10 MB не отклоняются, если они меньше `UPLOAD_MAX_BYTES`.
  Сохранено исходное бизнес-поведение: такие файлы помечаются как suspicious.
- Пагинация теперь ограничена `PAGINATION_DEFAULT_LIMIT` и
  `PAGINATION_MAX_LIMIT`, но response shape остается обычным JSON-массивом.
- При переходе на новый storage volume существующие локальные файлы из старого
  `backend/storage/files` не переедут автоматически. Если dev-данные нужны,
  перенесите файлы в volume `/var/lib/sputnik/files` или временно задайте
  совместимый `STORAGE_DIR`.
- В этой рабочей среде на момент документирования host-порт `8000` уже занят
  локальным `python/uvicorn`. Compose с `127.0.0.1:8000:8000` потребует
  остановить старый процесс или временно изменить host-порт.
