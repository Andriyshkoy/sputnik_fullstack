# Sputnik frontend

Next.js frontend for the file exchange MVP. The app is served under `/test`, so the local URL is `http://127.0.0.1:3000/test`.

## Environment

Create a local env file from the example:

```bash
cp .env.example .env.local
```

Variables:

- `NEXT_PUBLIC_API_BASE_URL` - browser-visible backend API URL. For local and Docker dev use `http://127.0.0.1:8000`, not a Docker service name.

`NEXT_PUBLIC_*` values are embedded by Next.js during build. Rebuild the frontend image after changing them for Docker.
Do not put shared API tokens in `NEXT_PUBLIC_*` variables: they are public in the browser bundle. For auth-enabled shared/staging/prod environments, use a server-side proxy/BFF or user/session auth. The browser frontend must not store a shared API token.

## Commands

```bash
npm ci
npm run dev
npm run lint
npm run typecheck
npm run test
npm run build
```

`npm run check` runs lint, typecheck, and tests.

## Docker

From the repository root:

```bash
docker compose -f docker-compose.dev.yml up --build frontend
```

The compose build passes `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000` so browser requests go to the host-published backend at `http://127.0.0.1:8000`.

For a direct image build:

```bash
docker build \
  --build-arg NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 \
  -t sputnik-frontend \
  .
docker run --rm -p 3000:3000 sputnik-frontend
```

Open `http://127.0.0.1:3000/test`.
