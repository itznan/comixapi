# ComixAPI

[![CI](https://github.com/itznan/comixapi/actions/workflows/ci.yml/badge.svg)](https://github.com/itznan/comixapi/actions/workflows/ci.yml)
[![CodeQL](https://github.com/itznan/comixapi/actions/workflows/codeql.yml/badge.svg)](https://github.com/itznan/comixapi/actions/workflows/codeql.yml)
![Python Versions](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.100%2B-009688.svg?logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/docker-ready-2496ED.svg?logo=docker&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

> **High-performance FastAPI manga API, manhwa API & comic REST API for Comix (`comix.li`, `comix.st`, `comix.ws` — formerly `comix.to`). Docker-ready scraper & reader backend with interactive Swagger UI, CORS image proxy, SFW filtering, and PDF, CBZ & EPUB chapter downloads.**

*Looking for the standalone terminal CLI tool? Check out [comix-downloader](https://github.com/itznan/comix-downloader).*

---

## Features

- **Interactive API Documentation**: Auto-generated **Swagger UI (`/docs`)**, **ReDoc (`/redoc`)**, and OpenAPI schema (`/openapi.json`).
- **CORS & CORP Image Proxy**: Built-in `/api/image` proxy with SSRF protection, 20 MB limit, and permissive CORS / Cross-Origin-Resource-Policy headers so manga and comic pages render directly in web readers.
- **Complete Search, Browse & Filter API**: Query manga, manhwa, comics, webtoons, and manhua by keyword, genre, demographic, release year, status, and sort order.
- **Full Comix Mirror Support**: Supports **`comix.li`**, **`comix.st`**, and **`comix.ws`** (configurable via `COMIX_BASE_URL`, supporting legacy `comix.to` workflows).
- **SFW / NSFW Filtering**: Suppress mature titles on homepage, search, browse, filter, and detail endpoints with `?sfw=true` or `?nsfw=false`.
- **Chapter & Scanlation Endpoints**: Retrieve deduplicated chapter lists, scanlation teams, and decrypted chapter page URLs.
- **User Library & Tracker Exports**: Endpoints for followed reading lists, reading history, and exports to **MyAnimeList** (MAL XML), **AniList** (JSON), CSV, JSON, and TXT.
- **On-Demand PDF, CBZ & EPUB Downloads**: `POST` endpoints to download chapters or merged volumes as `.pdf`, `.cbz` (with `ComicInfo.xml` & cover art for **Kavita**, **Komga**, **Mihon**, and **Tachiyomi**), or `.epub`.
- **Client Security Emulation**: Embedded Node.js signer VM (`comix_signer.js`) for request signing and `x-enc` decryption.
- **Docker & Production Ready**: Pre-configured `Dockerfile` (with Python 3.11, Node.js, and `aria2`) and `docker-compose.yml` with health checks.

---

## Quick Start

### 1. Run with Docker Compose (Recommended)

Start the containerized FastAPI service with persistent downloads in one command:

```bash
docker compose up -d
```

* **Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
* **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)
* **Health Check:** [http://localhost:8000/api/health](http://localhost:8000/api/health)

---

### 2. Run Locally with Python

1. **Clone the repository:**
   ```bash
   git clone https://github.com/itznan/comixapi.git
   cd comixapi
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
   *(Requires **Python 3.10+** and **Node.js 18+** for client security VM computation. Install `aria2c` optionally for faster downloads.)*

3. **Start the API server:**
   ```bash
   python main.py
   # or with Uvicorn directly:
   uvicorn src.server:app --host 0.0.0.0 --port 8000 --reload
   ```

---

## REST API Endpoints Reference

All responses follow standard HTTP/JSON semantics with CORS enabled for web manga readers, mobile clients, Discord bots, and dashboards.

### Core & Image Proxy

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Redirects automatically to `/docs` (Swagger UI) |
| `GET` | `/api/health` | Service health status, version, and `aria2c` accelerator availability |
| `GET` | `/api/image?url=...` | CORS & CORP image proxy with SSRF protection for browser `<img>` tags |

### Manga Reader API (Search, Browse, Filter & Read)

| Method | Endpoint | Query Parameters | Description |
|---|---|---|---|
| `GET` | `/api/manga/home` | `sfw`, `nsfw` | Homepage feed (`popular` trending + `latest` updates) |
| `GET` | `/api/manga/search` | `q`, `sfw`, `nsfw`, `type`/`types[]`, `status`, `genre`/`genres[]`, `content_rating[]`, `demographic`/`demographics`, `sort`, `year_from`, `year_to`, `page`, `limit` | Advanced manga/manhwa/comic search with pagination |
| `GET` | `/api/manga/browse` | `sfw`, `nsfw`, `sort`, `page`, `limit`, `type`/`types[]`, `status`, `demographic`/`demographics` | Paginated catalogue browsing (`newest` by default) |
| `GET` | `/api/manga/filter` | `genres`/`genre`/`genres[]`, `type`/`types[]`, `status`, `demographic`/`demographics`, `content_rating[]`, `sort`, `sfw`, `nsfw`, `page`, `limit` | Filter manga by genres, type, status, and demographic |
| `GET` | `/api/manga/read` | `chapterId` (or `chapter_id`) | Fetch decrypted chapter page URLs wrapped in `/api/image` proxy |
| `GET` | `/api/chapter/{chapter_id}/pages` | | REST path alias for `/api/manga/read` |
| `GET` | `/api/manga/collections/{id}` | | Curated collection metadata and mapped comic items |

### Manga Details, Chapters & Scanlation Groups

| Method | Endpoint | Query Parameters | Description |
|---|---|---|---|
| `GET` | `/api/manga/{slug_or_id}` | `sfw` | Full metadata, synopsis, authors, artists, genres & scanlation groups |
| `GET` | `/api/title/{slug_or_id}` | `sfw` | Alias for `/api/manga/{slug_or_id}` |
| `GET` | `/api/manga/{slug_or_id}/chapters` | `lang`, `group`, `range`, `page`, `limit`, `scanlation_group_id` | Paginated or range-filtered deduplicated chapter list |
| `GET` | `/api/title/{slug_or_id}/chapters` | `lang`, `group`, `range`, `page`, `limit`, `scanlation_group_id` | Alias for `/api/manga/{slug_or_id}/chapters` |
| `GET` | `/api/manga/{slug_or_id}/groups` | | List all scanlation groups for a title |
| `GET` | `/api/title/{slug_or_id}/groups` | | Alias for `/api/manga/{slug_or_id}/groups` |

### Collections & Discovery

| Method | Endpoint | Query Parameters | Description |
|---|---|---|---|
| `GET` | `/api/collections/{collection_id}` | | Retrieve raw items inside a curated reading collection |
| `GET` | `/api/collection/{id}` | | Alias for `/api/collections/{collection_id}` |
| `GET` | `/api/search` | `q`, `type`, `status`, `genres`/`genre`, `demographics`/`demographic`, `sort`, `limit` | Legacy keyword search endpoint |
| `GET` | `/api/trending` | `trend_type`/`type` (`trending`, `follows`), `days` (`1`, `7`, `30`), `limit` | Trending and most-followed comics |

### User Library & Exports

Pass account cookies per request via the `X-Comix-Cookies` header or server-wide via `COMIX_COOKIES` / `COMIX_COOKIES_FILE`.

| Method | Endpoint | Query Parameters | Description |
|---|---|---|---|
| `GET` | `/api/user/following` | `folder` (`reading`, `completed`, `paused`, `dropped`, `planning`), `limit` | Get followed/bookmarked reading list |
| `GET` | `/api/following` | `folder`, `limit` | Alias for `/api/user/following` |
| `GET` | `/api/user/history` | `page`, `limit` | Get account reading history |
| `GET` | `/api/history` | `page`, `limit` | Alias for `/api/user/history` |
| `GET` | `/api/user/export` | `format` (`mal`, `anilist`, `csv`, `json`, `txt`) | Export reading list to MyAnimeList XML, AniList JSON, CSV, JSON, or TXT |

### Document Downloader (`CBZ`, `PDF`, `EPUB`)

| Method | Endpoint | JSON Body Fields | Description |
|---|---|---|---|
| `POST` | `/api/download/chapter` | `manga`, `chapter_number`, `format` (`cbz`, `pdf`, `epub`, `both`), `preferred_group` | Download and package a single chapter |
| `POST` | `/api/download/series` | `manga`, `chapter_range` (`latest`, `1-5`, `10+`, `all`), `format` (`cbz`, `pdf`, `epub`), `merge`, `preferred_group` | Batch download chapters with optional volume merge |

---

## Interactive Documentation

Test queries, inspect request schemas, and execute live API calls directly from your browser:

* **Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
* **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)
* **OpenAPI Schema:** [http://localhost:8000/openapi.json](http://localhost:8000/openapi.json)

---

## Configuration & Environment Variables

| Variable | Description | Default |
|---|---|---|
| `HOST` | Server bind interface (`main.py`) | `0.0.0.0` |
| `PORT` | Server listen port (`main.py`) | `8000` |
| `RELOAD` | Enable Uvicorn auto-reload (`true` / `false`, `main.py`) | `false` |
| `COMIX_BASE_URL` | Default Comix mirror (`comix.li`, `comix.st`, or `comix.ws`) | `https://comix.li` |
| `COMIX_COOKIES` | Optional `Cookie` header string or Netscape cookie text for user routes | *Unset* |
| `COMIX_COOKIES_FILE` | Optional path to a Netscape `cookies.txt` file for user routes | *Unset* |

---

## Testing & Quality Assurance

Run the test suite with coverage:

```bash
pytest -v --cov=src
```

Verify all API commands and routes:

```bash
python tests/verify_all_commands.py
```

Lint with Ruff:

```bash
ruff check .
```

---

## Related Projects

- **[comix-downloader](https://github.com/itznan/comix-downloader)**: Free Python CLI manga, manhwa & comic downloader for Comix (`comix.li` / `comix.st` / `comix.ws`) supporting PDF, CBZ, EPUB, library sync, and `ComicInfo.xml` metadata.

---

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
