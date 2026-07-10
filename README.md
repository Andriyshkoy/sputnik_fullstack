## Тестовое задание на позицию Fullstack разработчика (Python + React)

**Вводные:**
1. Здесь представлен MVP проект файлообменника. Он позволяет загружать файлы, проверяет их на подозрительный контент и отправляет алерты;
2. Репозиторий содержит в себе бэкенд и фронтенд части;
3. В обоих частях присутствуют баги, неоптимизированный код, неудачные архитектурные решения.

**Задачи:**
1. Проведите рефакторинг бэкенда, не ломая бизнес-логики: предложите свое видение архитектуры и реализуйте его;
2. (Дополнительно) На бэкенде есть возможность неочевидной оптимизации - выполните ее;
3. (Дополнительно) Разбейте логику фронтенда на слои;

**Что было сделано:**
Полный отчет по backend/frontend изменениям: [docs/fullstack-refactor-summary.md](docs/fullstack-refactor-summary.md).
Детальный backend-only отчет: [docs/backend-refactor-summary.md](docs/backend-refactor-summary.md).

**Запуск:**
1. ```docker compose -f docker-compose.dev.yml up```

Миграции выполняет сервис `backend-migrate`; `backend`, `backend-worker` и
`backend-scheduler` стартуют после успешных миграций и healthy-проверок
Postgres/Redis.

Postgres внутри Docker доступен как `backend-db:5432`, с хоста - как
`127.0.0.1:5433`. API и frontend публикуются только на loopback:
`http://127.0.0.1:8000/docs` и `http://127.0.0.1:3000/test`.
Celery использует `REDIS_URL=redis://backend-redis:6379/0`. `backend-scheduler`
запускает celery beat и раз в несколько секунд публикует задачу восстановления
pending processing jobs, если initial publish после upload не дошел до broker.

Загруженные файлы в dev хранятся в `STORAGE_DIR=/var/lib/sputnik/files` на
named volume `backend-storage-volume`, отдельно от bind-mounted `/backend`,
чтобы uvicorn `--reload` не следил за пользовательскими файлами.

Business endpoints защищены feature-gated Bearer auth. В dev auth выключен:
`API_AUTH_ENABLED=false`. Для shared/staging/prod включите
`API_AUTH_ENABLED=true` и задайте `API_AUTH_TOKEN`; без токена приложение не
стартует. Browser frontend не должен хранить shared API token.
Для shared/staging/prod задайте `CORS_ALLOWED_ORIGINS` comma-separated списком
frontend origins, которым разрешен browser-доступ к API.

Upload limits задаются через `UPLOAD_MAX_BYTES` для размера файла в stream и
`UPLOAD_MAX_REQUEST_BYTES` для раннего отсечения больших HTTP requests по
`Content-Length`. Файлы больше 10 MB, но меньше `UPLOAD_MAX_BYTES`, не
отклоняются и по-прежнему помечаются как suspicious business-правилом.

List endpoints ограничены настройками `PAGINATION_DEFAULT_LIMIT` и
`PAGINATION_MAX_LIMIT`; response shape остается обычным JSON-массивом.

`.env.dev` содержит только dev-defaults и подключается через `env_file`.
Не используйте эти значения в shared/staging/prod окружениях; для них
задайте собственный env-файл или переопределения секретов.

В `docker-compose.dev.yml` версии инфраструктурных образов закреплены:
`postgres:17` и `redis:7.4`; backend image использует закрепленный
`ghcr.io/astral-sh/uv:0.11.26` вместо `latest`. Для Postgres намеренно
используется старый mount `backend-db-volume:/var/lib/postgresql`: это
сохраняет структуру уже созданных PG17 dev-volume, где каталог данных
находится внутри volume как `data/`, и не требует миграции при обычном
обновлении compose.

Если локальный volume уже был создан или поврежден запуском
`postgres:latest`/PostgreSQL 18 или промежуточной конфигурацией с mount
`/var/lib/postgresql/data`, не переиспользуйте его вслепую. Если данные не
нужны, удалите только этот dev-volume после остановки compose:
`docker volume rm sputnik_test_task_backend-db-volume`. Это удалит локальные
данные dev-базы. Если данные нужны, сначала сделайте dump или перенесите их
вручную.


**Открыть фронт:** ```http://127.0.0.1:3000/test```

**Открыть бэк:** ```http://127.0.0.1:8000/docs```

**Frontend tooling:**

Из каталога `frontend`:

```bash
cp .env.example .env.local
npm ci
npm run dev
npm run lint
npm run typecheck
npm run test
npm run test:coverage
npm run build
```

`NEXT_PUBLIC_API_BASE_URL` должен указывать на URL, доступный браузеру. Для
локального запуска и Docker dev используйте `http://127.0.0.1:8000`, а не имя
Docker-сервиса. Не задавайте shared API token через `NEXT_PUBLIC_*`: такие
значения публичны в browser bundle. Для shared/staging/prod с включенным auth
нужен server-side proxy/BFF или user/session auth.

**Backend tooling:**

Из каталога `backend`:

```bash
uv lock --check
uv run pytest
uv run pytest --cov=src --cov-report=term-missing
uv run ruff check .
uv run mypy
```

Из корня репозитория тот же coverage gate можно запускать так:

```bash
uv run --project backend pytest backend/tests --cov=backend/src --cov-report=term-missing
```
