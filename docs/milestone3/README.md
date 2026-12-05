# Milestone 3 release artefacts

This folder holds the copies the Milestone 3 specification asks for. To deploy,
sign in and run the demonstration scenarios, follow
[Run the M3 release with Docker](../../README.md#run-the-m3-release-with-docker)
in the root README. The evidence index is [docs/milestones/M3.md](../milestones/M3.md).

| File | Source | Purpose |
| --- | --- | --- |
| `docker-compose.yml` | `/docker-compose.yml` | Starts and connects the `backend` and `frontend` services; data lives in the `bytebites-data` volume |
| `docker/backend/Dockerfile` | `/docker/backend/Dockerfile` | Backend image `bytebites-backend:m3` (FastAPI, one Uvicorn worker, seeded data in `/srv/data`) |
| `docker/frontend/Dockerfile` | `/docker/frontend/Dockerfile` | Frontend image `bytebites-frontend:m3` (nginx serving `/app/`) |
| `docker/frontend/nginx.conf` | `/docker/frontend/nginx.conf` | Serves the pages at `/app/` and proxies every other path (API, `/docs`, `/openapi.json`) to `backend:8000` |
| `.dockerignore` | `/.dockerignore` | Keeps local files out of the build context |
| `data/*.json` | `/data/*.json` | Demonstration data and accounts baked into the backend image |

The only application settings are the environment variables `FOOD_DELIVERY_DATA_DIR=/srv/data`, set in
the backend Dockerfile and the Compose file, and the optional `BYTEBITES_PORT`
(host port, default `8080`). No `.env` file is needed.

The Compose copy runs as is: `docker compose -f docs/milestone3/docker-compose.yml up -d`
starts the same project as the root file. The Dockerfiles expect the repository
root as the build context; build the images with `scripts/build_release.sh`, not
from this folder.

`tests/test_release_artifacts.py` fails if any copy differs from its source by a
single byte. After changing a source file, copy it here again.
