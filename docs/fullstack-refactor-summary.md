# Fullstack refactor summary: что было сделано

## Контекст

Исходный проект - MVP файлообменника: пользователь загружает файл, backend
проверяет его на подозрительный контент, извлекает метаданные и создает
алерты. В ТЗ были три ключевых ожидания:

1. отрефакторить backend, не ломая бизнес-логику;
2. найти и реализовать неочевидную backend-оптимизацию;
3. дополнительно разложить frontend-логику на слои.

База сравнения - исходный репозиторий `origin/main` на коммите
`667effc Update README.md`. Основной набор backend/frontend изменений до
этого отчета состоит из шести рабочих коммитов поверх исходника:

| Коммит | Что меняет |
| --- | --- |
| `9c6feec` | Backend architecture, durable processing pipeline, storage/security hardening, migrations, tests. |
| `ab81a24` | Configurable backend CORS origins. |
| `8681065` | Frontend quality tooling: pinned deps, ESLint, strict TypeScript, Vitest. |
| `ce48b3c` | Layered frontend dashboard and file/alert workflows. |
| `07a14d3` | Frontend Docker/env configuration. |
| `b14e286` | README updates for frontend setup and auth constraints. |

Детальный backend-only отчет оставлен отдельно:
[backend-refactor-summary.md](backend-refactor-summary.md).

## Краткий результат

Backend был переведен из монолитной структуры в слоистую архитектуру с
отдельными API, domain rules, repositories, application services, storage и
worker entrypoints. Обработка файлов стала durable: после upload создается
запись processing job в БД, а Celery publish/recovery больше не является
единственной точкой надежности.

Неочевидная оптимизация backend - отказ от полного чтения файла в память.
Upload теперь сохраняется streaming-ом, а metadata extraction читает большие
файлы чанками. Это снижает пиковое потребление памяти и делает поведение
предсказуемее на файлах больше нескольких мегабайт.

Frontend был вынесен из одного большого `page.tsx` в слои `shared`,
`entities`, `features` и `widgets`. Помимо исходной загрузки и списков, UI
теперь покрывает детали файла, редактирование названия, удаление, скачивание,
пагинацию, refresh и polling статусов обработки.

## Что было до изменений

### Backend

Backend был сконцентрирован вокруг нескольких файлов:

- `backend/src/app.py` содержал FastAPI app/routes, CORS и прямой запуск Celery
  task после upload.
- `backend/src/service.py` сам собирал `DB_URL`, создавал SQLAlchemy engine,
  открывал session, читал upload целиком через `await upload_file.read()`,
  писал файл в storage и выбрасывал HTTP-specific ошибки.
- `backend/src/tasks.py` содержал Celery app, DB session и весь pipeline
  `scan -> metadata -> alert`.
- Модели были только `files` и `alerts`; не было `processing_jobs`, dedupe key
  для финальных алертов, CHECK constraints, индексов и cascade delete.
- Если файл был создан, но publish task в Redis/Celery не дошел, обработка
  могла потеряться без отдельного recovery-механизма.
- Dev compose использовал `postgres:latest` и `redis:latest`, простые
  `depends_on`, ручной `alembic upgrade head` и открытые host bindings.

### Frontend

Frontend был почти полностью одним client component:

- `frontend/src/app/page.tsx` содержал локальные типы, форматтеры, `fetch`,
  состояние, upload modal, таблицы файлов/алертов и обработку ошибок.
- API URL был захардкожен как `http://localhost:8000`.
- Были базовые workflows: загрузить файл, увидеть списки файлов и алертов,
  скачать файл.
- Не было details/edit/delete, независимой пагинации, polling async processing,
  перехода из алерта к файлу и общего API/error слоя.
- Tooling был минимальным: только `dev` и `build`, `next: latest`,
  TypeScript `strict: false`, `allowJs: true`, без lint/test/typecheck scripts.
- `frontend/README.md` был стандартным README от Next.js Docker example.

## Что стало после изменений

### Backend architecture

Backend разложен по зонам ответственности:

- `src/api` - FastAPI router, auth dependency, HTTP error adaptation.
- `src/core` - настройки и подключение к БД.
- `src/domain` - чистые бизнес-правила, доменные ошибки, статусы и
  pagination constraints.
- `src/repositories` - SQLAlchemy-доступ к `files`, `alerts`,
  `processing_jobs`.
- `src/services` - application use cases: upload, list/get/update/delete,
  download path, processing orchestration, UoW.
- `src/storage` - файловое хранилище, atomic writes, path guard, MIME sniffing.
- `src/workers` - Celery app, dispatch и task entrypoints.
- `src/transport` - HTTP-oriented error translation.

Зачем: HTTP, БД, файловое хранилище, Celery и бизнес-правила больше не смешаны
в одном модуле. Это делает код тестируемым, снижает связность и упрощает
дальнейшее сопровождение.

### Durable processing pipeline

Upload теперь создает запись файла и durable job в таблице `processing_jobs`.
После commit в БД задача публикуется в Celery. Если publish временно не
получился, job остается в `pending`, а `backend-scheduler` через Celery beat
переопубликует runnable jobs.

Что добавлено:

- статусы job: `pending`, `processing`, `succeeded`, `failed`;
- attempts/max attempts, `available_at`, timestamps, `last_error`;
- recovery pending/retryable/stale jobs;
- Celery `acks_late`, `reject_on_worker_lost`, retry/backoff;
- идемпотентные terminal alerts через `dedupe_key` и partial unique index.

Зачем: обработка файла не должна зависеть от единственного успешного
`delay(...)` в момент upload. Повторные запуски worker/recovery не должны
создавать дубли финальных алертов.

### Upload и metadata optimization

Реализована backend-оптимизация, которую не видно из API-контракта:

- upload пишется streaming-ом чанками по 1 MB;
- фактический размер ограничивается через `UPLOAD_MAX_BYTES`;
- HTTP request рано отсекается через `UPLOAD_MAX_REQUEST_BYTES` и
  `Content-Length`;
- запись atomic: временный файл заменяется финальным только после успешной
  записи;
- при ошибке БД сохраненный файл очищается;
- metadata extraction для text/pdf читает файл чанками, а не через полный
  `read_text()`/`read_bytes()`.

Зачем: исходная реализация держала весь upload и metadata input в памяти.
Новая реализация лучше масштабируется по размеру файла и уменьшает риск
пикового потребления памяти.

### Backend security и schema hardening

Добавлено:

- feature-gated Bearer auth для business endpoints;
- constant-time token compare;
- `X-Content-Type-Options: nosniff` для responses;
- configurable CORS через `CORS_ALLOWED_ORIGINS`;
- loopback-only публикация API/frontend/Postgres в dev compose;
- Redis не публикуется на host;
- path guard для storage read/delete;
- CHECK constraints для статусов и размеров;
- индексы для списков и processing job selection;
- cascade delete для связанных alerts/jobs;
- pinned infrastructure images и healthchecks.

Зачем: MVP остается удобным для dev, но получает предсказуемые границы
безопасности и меньше зависит от случайного runtime-состояния.

### Frontend layers

Frontend теперь организован так:

- `src/shared` - env config, API client, error parsing, download helper,
  форматтеры, общие UI controls.
- `src/entities/file` - типы, file API, status helpers, file UI components.
- `src/entities/alert` - типы, alert API, level helpers, alert UI components.
- `src/features` - upload, refresh/dashboard state, file details, edit title,
  delete file.
- `src/widgets/file-dashboard` - сборка основного экрана.
- `src/app/page.tsx` - тонкий entrypoint в dashboard widget.

Зачем: исходный `page.tsx` был hard-to-review монолитом. После разделения
видно, где API, где доменные типы, где user workflows, а где композиция экрана.

### Frontend workflows

Реализованы и сохранены основные пользовательские сценарии:

- открыть dashboard на `/test`;
- загрузить файл через modal с проверкой title/file;
- увидеть списки файлов и алертов;
- обновить dashboard вручную;
- видеть processing и scan statuses;
- открыть детали файла и metadata JSON;
- перейти из alert к связанному файлу;
- изменить название файла;
- скачать файл через blob download;
- удалить файл с подтверждением;
- независимо пагинировать файлы и алерты через `limit/offset`;
- автоматически обновлять видимую страницу и открытый файл, пока есть
  `uploaded` или `processing`.

После upload UI сбрасывает список файлов на первую страницу, оптимистично
добавляет новый файл наверх и запускает refresh/polling. Это закрывает кейс,
когда пользователь находился на другой странице и не видел только что
загруженный файл.

Отдельно закрыт UX-долг upload modal, унаследованный от исходного frontend:
validation/API ошибки больше не уходят в общий dashboard alert, а остаются
локальными для modal и показываются внутри открытого modal. Закрытие через
cancel, header close или backdrop сбрасывает title/file/error. Failed upload
сохраняет введенное название и выбранный файл для retry, а successful upload
оставляет прежнее поведение: форма сбрасывается, modal закрывается, dashboard
обновляется.

### Frontend API и безопасность конфигурации

Добавлен общий `apiRequest` с:

- `NEXT_PUBLIC_API_BASE_URL`;
- JSON/FormData handling;
- FastAPI error detail parsing;
- единым download helper;
- отсутствием browser-side shared Bearer token.

Важно: `NEXT_PUBLIC_*` переменные встраиваются в browser bundle. Поэтому
shared `API_AUTH_TOKEN` не передается во frontend и не должен появляться в
`NEXT_PUBLIC_*`. Для shared/staging/prod с включенным backend auth нужен
server-side proxy/BFF или user/session auth.

## DevOps и запуск

Основной dev-запуск:

```bash
docker compose -f docker-compose.dev.yml up
```

Ожидаемые URL:

- backend docs: `http://127.0.0.1:8000/docs`;
- frontend: `http://127.0.0.1:3000/test`.

Compose теперь содержит:

- `backend-migrate` как one-shot service для Alembic migrations;
- `backend`, `backend-worker`, `backend-scheduler`;
- healthchecks для Postgres/Redis;
- `postgres:17`, `redis:7.4`, pinned `uv`;
- named volume для БД;
- named volume `backend-storage-volume` для uploaded files;
- frontend build arg `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000`.

Зачем: локальный запуск стал ближе к реальному runtime: миграции выполняются
автоматически, сервисы ждут зависимости, worker и scheduler стартуют отдельно.

## Проверки качества

Backend quality gates:

```bash
cd backend
uv lock --check
uv run pytest
uv run pytest --cov=src --cov-report=term-missing
uv run ruff check .
uv run mypy
```

Root-level backend coverage gate:

```bash
uv run --project backend pytest backend/tests --cov=backend/src --cov-report=term-missing
```

Frontend quality gates:

```bash
cd frontend
npm run lint
npm run typecheck
npm run test:coverage
npm run build
npm audit --audit-level=moderate
```

Также проверялся Docker/compose уровень:

```bash
docker compose -f docker-compose.dev.yml config --quiet
docker compose -f docker-compose.dev.yml build frontend
```

Перед финальным разбиением frontend-коммитов был выполнен runtime smoke на
compose-стеке с временными override-портами: frontend `/test` вернул 200, а
backend workflow `upload -> detail -> patch -> download -> delete` прошел
успешно.

Последний зафиксированный результат проверок:

- frontend: lint/typecheck/test/build/audit прошли, 22 test files и 141 tests,
  coverage 100%;
- backend: `pytest backend/tests` прошел, 176 tests, coverage 95.65%;
- backend: `ruff check backend` и `mypy backend/src` прошли;
- compose config и frontend Docker build прошли.

## Совместимость и tradeoffs

- Dev auth выключен через `API_AUTH_ENABLED=false`. Для shared/staging/prod
  нужно включить `API_AUTH_ENABLED=true` и задать `API_AUTH_TOKEN`.
- Browser frontend не хранит shared API token. Для auth-enabled окружений нужен
  BFF/session auth.
- Файлы больше 10 MB, но меньше `UPLOAD_MAX_BYTES`, не отклоняются. Это
  сохраненная бизнес-логика: такие файлы помечаются suspicious.
- List endpoints остались JSON-массивами без `total`. Поэтому frontend
  определяет `hasNext` как `items.length === limit`; если последняя страница
  ровно полная, возможен переход на пустую следующую страницу.
- Recovery pending processing jobs зависит от `backend-scheduler`.
- Старые локальные файлы из прежнего `backend/storage/files` не мигрируют
  автоматически в новый `backend-storage-volume`.
- `NEXT_PUBLIC_API_BASE_URL` встраивается на build time, поэтому Docker image
  нужно пересобрать после изменения API URL.

## Что именно закрывает ТЗ

- Backend refactor без изменения бизнес-смысла: upload/list/detail/edit/delete,
  scan, metadata и alerts сохранены, но перенесены в поддерживаемые слои.
- Неочевидная backend-оптимизация: streaming upload и chunk-based metadata
  extraction вместо полного чтения файла в память.
- Frontend split into layers: `shared`, `entities`, `features`, `widgets`,
  тонкий `app/page.tsx`.
- Дополнительно усилены runtime, безопасность, схема БД, тесты и документация.
