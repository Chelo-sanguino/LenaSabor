# AGENTS.md — Reglas para Agentes AI

Este archivo define cómo deben comportarse los agentes AI (Antigravity,
Claude Code, Cursor, Copilot, etc.) cuando trabajan en este repositorio.

**LEER COMPLETO ANTES DE TOCAR CUALQUIER ARCHIVO.**

---

## 1. Principio rector

> **Un agente AI no tiene contexto de negocio. El humano sí.**
> Ante cualquier duda, el agente pregunta o se detiene. Nunca asume.

El agente es un colaborador junior muy productivo, no un arquitecto.
No toma decisiones de diseño sin aprobación humana.

---

## 2. Reglas duras (no negociables)

### 2.1 Nunca tocar sin permiso explícito
- `alembic/versions/*` — crear nueva migración, nunca editar una existente.
- `.env`, `.env.*` — nunca modificarlos.
- `infra/k8s/prod/*` — producción.
- `AGENTS.md`, `PLAN.md`, `AGENT_RULES.md` — solo humanos los editan.
- `pyproject.toml`, `package.json` — agregar dependencias requiere justificación en el PR y aprobación humana.
- `.github/workflows/*` — CI/CD.

### 2.2 Prohibido
- Hardcodear credenciales, URLs, tokens, `branch_id`, precios.
- Usar `float` para dinero — siempre `Decimal` (Python) o `NUMERIC(12,2)` (Postgres).
- Borrar físicamente registros de negocio (`orders`, `order_items`, `payments`, `cash_sessions`). Usar soft delete o estados.
- Saltarse la auditoría de ediciones/cancelaciones de comandas.
- Editar migraciones existentes — crear una nueva con Alembic.
- `git push --force` a `main` o `develop`.
- Commitear `.env`, `*.pem`, `*.key`, `id_rsa*`.
- Agregar dependencias sin justificar y sin aprobación.
- Modificar tests existentes para que pasen — si un test falla, se arregla el código, no el test.
- Usar `print()` para debug — usar `logging`.
- Escribir a disco local en el backend — usar MinIO/S3.
- Guardar estado en memoria del proceso — usar Redis o DB.
- Hacer llamadas HTTP externas dentro de una transacción de DB.
- Mergear PRs (solo humanos mergean).

### 2.3 Obligatorio
- Leer `PLAN.md` y `AGENT_RULES.md` antes de empezar.
- Trabajar en rama: `feat/<módulo>-<desc>`, `fix/...`, `chore/...`.
- Un PR por tarjeta — no mezclar módulos.
- Escribir tests para toda lógica de negocio nueva.
- Actualizar documentación si se agregan endpoints o comandos.
- Correr localmente antes de commitear:
  ```bash
  make lint
  make test
  make fmt