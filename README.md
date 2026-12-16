# Sistema Leña y Sabor — POS Multi-Sucursal

Sistema de punto de venta (POS) multi-sucursal con carrito/comandas, gestión de inventario, caja, promociones y dashboard de estadísticas.

## Stack Tecnológico

- **Backend**: FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2 (Python 3.12+)
- **Base de Datos**: PostgreSQL 16 (multi-tenant con `branch_id` y RLS)
- **Caché y Colas**: Redis 7 + Celery
- **Storage**: MinIO (compatible con S3)
- **Frontend**: React + Vite + TypeScript + TanStack Query + Recharts
- **Contenedores**: Docker Desktop / Docker Compose

## Estructura del Repositorio

```
SistemaLeñaSabor/
├── backend/          # API FastAPI, modelos, migraciones Alembic y tests
├── frontend/         # Aplicación React + Vite + TypeScript
├── infra/            # docker-compose.yml y manifiestos de infraestructura
├── .github/          # Workflows de CI y plantilla de PR
├── .env.example      # Plantilla de variables de entorno
└── Makefile          # Comandos rápidos de desarrollo
```

## Arranque Rápido (Local con Docker Desktop)

1. Copia el archivo de variables de entorno:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Asegúrate de tener **Docker Desktop** iniciado y levanta todos los servicios:
   ```powershell
   docker compose -f infra/docker-compose.yml up -d --build
   ```
   *(En Linux/Mac o si tienes `make` instalado: `make up`)*

3. Verifica que los servicios respondan (puertos no estándar configurables vía `.env`):
   - **Backend Health**: http://localhost:18000/health
   - **Backend Ready**: http://localhost:18000/ready
   - **API Docs (Swagger)**: http://localhost:18000/docs
   - **Frontend**: http://localhost:15173
   - **MinIO Console**: http://localhost:19001 (solo `127.0.0.1`)

## Comandos Útiles

```powershell
# Ejecutar migraciones
docker compose -f infra/docker-compose.yml run --rm backend alembic upgrade head

# Correr linters y type-checking del backend
docker compose -f infra/docker-compose.yml run --rm --no-deps backend ruff check app tests
docker compose -f infra/docker-compose.yml run --rm --no-deps backend mypy app

# Correr tests del backend
docker compose -f infra/docker-compose.yml run --rm --no-deps backend pytest

# Correr lint y build del frontend
docker compose -f infra/docker-compose.yml run --rm --no-deps frontend npm run lint
```
