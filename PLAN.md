# PLAN.md — Plan de Desarrollo POS Multi-Sucursal

## 1. Metodología

**Kanban con iteraciones semanales.** Equipo chico + agentes AI.
Cada semana cierra con un incremento demostrable y desplegable en local.

### Ciclo semanal
- **Lunes**: planning (30 min) — elegir tarjetas, definir criterios de aceptación.
- **Martes a jueves**: desarrollo + code review (agentes incluidos).
- **Viernes AM**: demo interna + tests de regresión + changelog.
- **Viernes PM**: retrospectiva (15 min) + grooming del backlog.

### Reglas
1. Una tarjeta = una rama = un PR.
2. Ninguna tarjeta se cierra sin tests.
3. Ninguna tarjeta se cierra sin pasar CI.
4. Criterios de aceptación escritos antes de empezar.
5. WIP limit: máximo 3 tarjetas "in progress" por persona.
6. Definition of Done (sección 5).

### Columnas
`Backlog → Ready → In Progress → Review → QA → Done`

- **Ready**: criterios de aceptación, estimación y responsable.
- **Review**: PR abierto esperando revisión humana.
- **QA**: revisión funcional manual en local.

---

## 2. Stack

| Capa | Tecnología |
|---|---|
| Backend | FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2 |
| DB | PostgreSQL 16 (RLS para multi-tenant) |
| Caché/colas | Redis 7 + Celery (o ARQ) |
| PDF | WeasyPrint (HTML→PDF) |
| Storage | MinIO (local) → S3 (prod) |
| Frontend | React + Vite + TypeScript + TanStack Query + Recharts |
| Auth | JWT propio (argon2) |
| Tests | pytest + Testcontainers |
| Contenedores | Docker + docker-compose local |
| Orquestación | Kubernetes (después, con kind para probar) |

---

## 3. Módulos (orden de desarrollo)

| # | Módulo | Depende de | Prioridad | Semanas |
|---|--------|-----------|-----------|---------|
| 0 | Fundaciones (infra + esqueleto) | — | Crítica | 1 |
| 1 | Auth + Sucursales + Usuarios | 0 | Crítica | 2 |
| 2 | Catálogo (productos, categorías, modificadores) | 1 | Alta | 3 |
| 3 | Órdenes / Carrito / Comandas + Auditoría | 2 | Crítica | 4-5 |
| 4 | Pagos + Ticket PDF + business_date | 3 | Crítica | 6 |
| 5 | Caja (apertura, cierre, cuadre PDF) | 4 | Crítica | 7 |
| 6 | Inventario (movimientos, alertas) | 2 | Alta | 8 |
| 7 | Promociones | 2, 4 | Media | 9 |
| 8 | Dashboard dueño (KPIs, gráficos, auditoría) | 4, 5, 7 | Alta | 10 |
| 9 | Reportes (día/mes/año, por canal, export) | 4, 8 | Media | 11 |
| 10 | Preparación K8s (manifiestos + kind) | Todos | Baja | 12 |
| 11 | Impresora térmica (cuando llegue el modelo) | 4 | Futura | — |

---

## 4. Detalle por módulo

### Módulo 0 — Fundaciones
**Objetivo**: repo listo, entorno local reproducible, CI funcionando.

**Tareas**:
- [ ] Monorepo: `backend/`, `frontend/`, `infra/`
- [ ] `docker-compose.yml` con Postgres 16, Redis 7, MinIO, backend, frontend
- [ ] FastAPI hello world + `/health` + `/ready`
- [ ] Alembic configurado con primera migración vacía
- [ ] Frontend Vite + React + TS + TanStack Query + Recharts
- [ ] `pyproject.toml` con `uv` o `poetry`, ruff, mypy, pytest
- [ ] GitHub Actions: lint + tests + build de imagen
- [ ] `README.md` con instrucciones de arranque
- [ ] `.env.example` con todas las variables
- [ ] `Makefile` con `lint`, `test`, `fmt`, `build`, `up`, `down`

**Criterios de aceptación**:
- `docker compose up` levanta todo y `/health` responde 200.
- `pytest` corre y pasa (aunque sea 1 test trivial).
- `ruff check` y `mypy` pasan sin errores.
- CI verde en el primer PR.

**Riesgos**: versiones incompatibles de dependencias, problemas de red en Docker.

---

### Módulo 1 — Auth + Sucursales + Usuarios
**Objetivo**: login funcional, roles por sucursal, RLS activo en Postgres.

**Tareas**:
- [ ] Tablas: `branches`, `users`, `user_branches`
- [ ] Roles: `owner`, `manager`, `cashier`
- [ ] Endpoints: `POST /auth/login`, `POST /auth/refresh`, `GET /auth/me`
- [ ] JWT con `branch_id` y `role` en el payload
- [ ] Middleware de autorización por rol y sucursal
- [ ] Row Level Security en Postgres (políticas por `branch_id`)
- [ ] Seed script: 1 sucursal, 1 owner, 1 manager, 1 cashier
- [ ] Frontend: pantalla de login + guard de rutas

**Criterios de aceptación**:
- Un `cashier` no puede ver datos de otra sucursal (test de integración).
- Un `cashier` no puede acceder a endpoints de `owner` (403).
- Refresh token funciona y expira correctamente.
- RLS probado con un test que intenta cruzar `branch_id`.

**Riesgos**: RLS mal configurado bloquea todo; hacer test explícito.

---

### Módulo 2 — Catálogo
**Objetivo**: CRUD de productos, categorías y modificadores.

**Tareas**:
- [ ] Tablas: `categories`, `products`, `product_modifiers`
- [ ] Endpoints CRUD con filtros por `branch_id`
- [ ] Validación de precios (Decimal, no float)
- [ ] Soft delete (`active = false`) en lugar de DELETE físico
- [ ] Frontend: pantalla de catálogo con búsqueda y filtros

**Criterios de aceptación**:
- No se puede borrar una categoría con productos activos.
- Precios como `NUMERIC(12,2)`, nunca `FLOAT`.
- Búsqueda por nombre funciona con acentos.
- Tests de integración para cada endpoint.

---

### Módulo 3 — Órdenes / Carrito / Comandas + Auditoría
**Objetivo**: armar pedidos, editarlos y auditar toda edición.

**Tareas**:
- [ ] Tablas: `orders`, `order_items`, `order_item_edits`
- [ ] Estados: `open → sent_to_kitchen → ready → delivered → paid | cancelled`
- [ ] Endpoints:
  - `POST /orders` (crear borrador)
  - `POST /orders/:id/items` (agregar)
  - `PATCH /orders/:id/items/:itemId` (modificar — solo si `open`)
  - `DELETE /orders/:id/items/:itemId` (eliminar — solo si `open`, si no → cancelar con motivo)
  - `POST /orders/:id/items/:itemId/cancel` (con motivo obligatorio)
  - `PATCH /orders/:id/status` (transiciones válidas)
- [ ] Registro en `order_item_edits` con `before_snapshot`, `after_snapshot`, `reason`, `edited_by`
- [ ] Snapshots de nombre y precio en `order_items`
- [ ] Frontend: pantalla POS con carrito editable

**Criterios de aceptación**:
- No se puede eliminar un ítem ya enviado a cocina sin motivo.
- Toda edición/cancelación queda en `order_item_edits`.
- Los `order_items` nunca se borran físicamente.
- Transiciones de estado inválidas devuelven 409.
- Test: cancelar un ítem genera registro de auditoría.

**Riesgos**: estados inconsistentes; usar máquina de estados explícita.

---

### Módulo 4 — Pagos + Ticket PDF + business_date
**Objetivo**: cobrar, generar ticket PDF, cerrar el ciclo de la orden.

**Tareas**:
- [ ] Tabla: `payments`
- [ ] Endpoint `POST /orders/:id/pay` con `Idempotency-Key`
- [ ] Cálculo de `business_date` según `branches.business_day_cutoff`
- [ ] Snapshot de orden al pagar (`order_snapshot` JSONB)
- [ ] Generación de PDF con WeasyPrint (template `ticket.html`)
- [ ] Guardar PDF en MinIO: `tickets/{branch_id}/{order_id}.pdf`
- [ ] Endpoint `GET /orders/:id/ticket.pdf`
- [ ] Worker Celery: descuento de inventario al pagar
- [ ] Frontend: pantalla de cobro + descarga de PDF

**Criterios de aceptación**:
- Pago con la misma `Idempotency-Key` no duplica.
- El PDF se genera en < 2s para 20 ítems.
- El ticket refleja precios del momento, no los actuales.
- `business_date` correcto para ventas pasada la medianoche.
- Test: venta 01:30 con cutoff 02:00 → `business_date` del día anterior.

**Riesgos**: transacciones largas; descuento de inventario va en worker.

---

### Módulo 5 — Caja
**Objetivo**: apertura, cierre y cuadre con PDF.

**Tareas**:
- [ ] Tablas: `cash_sessions`, `cash_session_summaries`
- [ ] `POST /cash-sessions` (abrir con monto inicial)
- [ ] `POST /cash-sessions/:id/close` (cerrar con monto contado)
- [ ] Regla: no cerrar con órdenes `open`/`sent_to_kitchen`
- [ ] Cálculo de esperado vs contado y diferencia
- [ ] PDF de cierre (`cash_close.html`) con desglose por método y canal
- [ ] Incluir sección de cancelaciones y ediciones del turno
- [ ] Frontend: pantalla de caja

**Criterios de aceptación**:
- No se puede cerrar caja con órdenes abiertas.
- El PDF muestra: apertura, ventas por método, por canal, cancelaciones, diferencia.
- Diferencia se calcula correctamente (test con casos borde).
- Una sucursal no puede tener dos cajas abiertas simultáneamente.

**Riesgos**: ventas que entran durante el cierre; usar transacción + lock.

---

### Módulo 6 — Inventario
**Objetivo**: stock por movimientos, descuento automático, alertas.

**Tareas**:
- [ ] Tablas: `inventory_items`, `inventory_movements`
- [ ] Tipos: `sale`, `restock`, `adjustment`, `waste`
- [ ] Worker que descuenta stock al pagar
- [ ] Alertas de `min_stock` (worker horario)
- [ ] Endpoints: CRUD items, `POST /inventory/movements`
- [ ] Frontend: pantalla de inventario + historial

**Criterios de aceptación**:
- El stock nunca se edita directo; siempre vía movimiento.
- Un ajuste manual requiere motivo.
- Al pagar una orden, el stock baja en < 5s (worker).
- Alerta visible en dashboard cuando stock < min_stock.
- Test: vender 3 unidades descuenta 3.

---

### Módulo 7 — Promociones
**Objetivo**: descuentos configurables, aplicados con snapshot y auditoría.

**Tareas**:
- [ ] Tablas: `promotions`, `promotion_redemptions`
- [ ] Tipos: `percent`, `fixed_amount`, `combo`, `happy_hour`
- [ ] Evaluación automática al agregar ítems (si califica)
- [ ] Override manual del cajero registrado en auditoría
- [ ] `promotion_snapshot` en la orden
- [ ] Endpoints CRUD (solo `owner`/`manager`)
- [ ] Frontend: pantalla de promos + indicador en carrito

**Criterios de aceptación**:
- Una promo no se aplica fuera de vigencia.
- Happy hour respeta `days_of_week` y `time_from/to` contra hora de la orden.
- Quitar una promo auto-aplicada queda auditado.
- Una sola promo por orden (regla por defecto).
- Test: promo de 10% en categoría bebidas solo descuenta bebidas.

---

### Módulo 8 — Dashboard del dueño
**Objetivo**: una pantalla con KPIs, gráficos y auditoría por sucursal.

**Tareas**:
- [ ] Endpoint `GET /dashboard/summary?branch_id=&period=`
- [ ] KPIs: ventas, pedidos, ticket promedio, margen, vs período anterior
- [ ] Series: ventas por día, por hora, por canal
- [ ] Top productos
- [ ] Sección auditoría: cancelaciones y ediciones (conteo + monto)
- [ ] Worker: tabla `sales_daily_summary` (agregado nocturno)
- [ ] Frontend: pantalla con selector de sucursal y período

**Criterios de aceptación**:
- Cambiar de sucursal recarga todos los datos.
- Cambiar período recalcula KPIs y comparativas.
- Dashboard carga en < 1s con datos de 200 tickets/día.
- Auditoría muestra listado detallado con filtros.
- Test: KPIs coinciden con queries directas a `orders`.

---

### Módulo 9 — Reportes
**Objetivo**: reportes día/mes/año, por canal, exportables.

**Tareas**:
- [ ] Endpoints:
  - `GET /reports/sales?group_by=day|month|year`
  - `GET /reports/sales/by-channel`
  - `GET /reports/sales/by-payment-method`
- [ ] Export CSV y XLSX
- [ ] Frontend: pantalla de reportes con filtros y botón exportar

**Criterios de aceptación**:
- Reportes usan `sales_daily_summary` cuando el período > 30 días.
- Export XLSX abre correctamente en Excel/LibreOffice.
- Totales cuadran con el dashboard del mismo período.

---

### Módulo 10 — Preparación K8s
**Objetivo**: manifiestos listos para cuando llegue la 2da sucursal.

**Tareas**:
- [ ] `infra/k8s/base/`: deployments, services, configmaps, ingress
- [ ] `infra/k8s/overlays/local/` para `kind`
- [ ] `infra/k8s/overlays/prod/` (placeholder)
- [ ] Secrets con `sealed-secrets` o `sops`
- [ ] `kind` config + script `make k8s-up`
- [ ] Probar la app completa en `kind`

**Criterios de aceptación**:
- `make k8s-up` levanta todo en `kind` y la app funciona.
- Manifiestos pasan `kubeconform`.
- Overlay `prod` documentado.

---

## 5. Definition of Done

Una tarjeta está Done solo si:
- [ ] Criterios de aceptación cumplidos y verificados.
- [ ] Tests unitarios e integración pasando.
- [ ] Caminos críticos cubiertos (dinero, auditoría).
- [ ] `ruff check` y `mypy` sin errores.
- [ ] CI verde.
- [ ] Sin TODO ni código comentado sin explicación.
- [ ] Documentación actualizada.
- [ ] Revisado por humano.
- [ ] Demo funcionando en local.
- [ ] Sin secretos hardcodeados.

---

## 6. Riesgos

| Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|
| RLS mal configurado filtra datos | Media | Crítico | Tests explícitos de aislamiento |
| Cálculo de `business_date` incorrecto | Alta | Alto | Tests con casos borde |
| Ediciones sin auditoría | Media | Crítico | Trigger en DB + test |
| Doble cobro por reintento | Media | Alto | Idempotency-Key + tests |
| PDF lento bloquea cobro | Media | Medio | Generación async + worker |
| Worker de inventario falla | Media | Medio | Retry con backoff + alerta |
| Agente AI rompe algo | Alta | Variable | Ver `AGENTS.md` |

---

## 7. Rituales

- **Daily** (15 min, async): qué hice, qué haré, bloqueos.
- **Planning semanal** (lunes, 30 min).
- **Demo** (viernes AM, 30 min).
- **Retro** (viernes PM, 15 min).
- **Grooming** (viernes PM, 20 min).

---

## 8. Backlog inicial

1. `#1` Setup monorepo + docker-compose (Módulo 0)
2. `#2` FastAPI hello world + `/health` + CI (Módulo 0)
3. `#3` Alembic + primera migración (Módulo 0)
4. `#4` Frontend Vite + React + TS + lint (Módulo 0)
5. `#5` Auth: login + JWT (Módulo 1)
6. `#6` Branches + Users + seed (Módulo 1)
7. `#7` RLS en Postgres + tests de aislamiento (Módulo 1)
8. `#8` CRUD productos + categorías (Módulo 2)
9. `#9` Órdenes: crear + agregar ítems (Módulo 3)
10. `#10` Auditoría de ediciones + cancelación con motivo (Módulo 3)