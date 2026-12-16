# AGENT_RULES.md — Reglas específicas para Antigravity

Este archivo complementa `AGENTS.md` con reglas específicas para el IDE
Antigravity y su agente. **Leer antes de iniciar cualquier tarea.**

---

## 1. Contexto del proyecto

- **Nombre**: POS Multi-Sucursal
- **Stack**: FastAPI (Python) + PostgreSQL 16 + Redis 7 + Celery + React (Vite) + MinIO
- **Metodología**: Kanban, iteraciones semanales
- **Estado actual**: Sprint 0 (fundaciones)
- **Deploy**: solo local por ahora (docker-compose). Kubernetes cuando llegue la 2da sucursal.
- **Multi-tenant**: sí, desde el día 1 (`branch_id` en toda tabla de negocio + RLS)
- **Idioma del código**: inglés (variables, funciones, tablas). Comentarios y docs en español.
- **Idioma de la UI**: español.

---

## 2. Cómo usar el agente en Antigravity

### 2.1 Antes de pedirle algo al agente
- Verificar que la tarjeta esté en columna **Ready** con criterios de aceptación escritos.
- Tener la rama `develop` actualizada localmente.
- Abrir `AGENTS.md`, `PLAN.md` y `AGENT_RULES.md` en el workspace (el agente los lee).
- Verificar que la rama de trabajo salga de `develop` actualizada.

### 2.2 Formato de prompt recomendado

```
Tarea: #<número> — <título de la tarjeta>
Módulo: <módulo del PLAN.md>
Criterios de aceptación:
- <criterio 1>
- <criterio 2>
- <criterio 3>

Restricciones:
- Seguir AGENTS.md y AGENT_RULES.md
- No tocar archivos fuera de <carpeta del módulo>
- Preguntar si hay ambigüedad

Entregable:
- Código + tests
- PR draft con checklist completo
```

### 2.3 Después de que el agente termina
- Revisar el diff completo (no solo los archivos que dice haber tocado).
- Correr `make lint && make test` localmente.
- Verificar que no tocó archivos de la lista 3.4 (prohibidos).
- Verificar que no hardcodeó secretos ni `branch_id`.
- Verificar que no usó `float` para dinero.
- Verificar que la auditoría esté intacta.
- Verificar que los tests nuevos cubren los criterios de aceptación.
- Si todo OK → aprobar y mergear (humano).
- Si algo mal → comentar en el PR y pedir corrección.

---

## 3. Reglas específicas de Antigravity

### 3.1 Contexto que el agente debe leer siempre
Al iniciar una sesión, el agente debe leer en este orden:
1. `AGENTS.md`
2. `PLAN.md`
3. `AGENT_RULES.md` (este archivo)
4. La tarjeta asignada
5. El código del módulo correspondiente

Si el agente no leyó estos archivos, el humano debe recordárselo antes de continuar.

### 3.2 Archivos que el agente puede modificar libremente
- `backend/app/**` (excepto migraciones existentes y config de seguridad)
- `backend/tests/**`
- `frontend/src/**`
- `docs/**` (excepto `PLAN.md`, `AGENTS.md`, `AGENT_RULES.md`)

### 3.3 Archivos que requieren aprobación humana explícita
- `backend/alembic/versions/*` (solo crear nuevas, nunca editar)
- `backend/pyproject.toml`
- `frontend/package.json`
- `.github/workflows/*`
- `infra/docker-compose.yml`
- `infra/k8s/**`
- `Makefile`
- `.env.example`
- `README.md`

### 3.4 Archivos prohibidos (nunca tocar)
- `.env`, `.env.*`
- `AGENTS.md`, `PLAN.md`, `AGENT_RULES.md`
- `infra/k8s/prod/*`
- Cualquier `*.pem`, `*.key`, `id_rsa*`
- `.git/config`, `.git/hooks/*`

### 3.5 Comandos permitidos
El agente puede ejecutar:
```bash
make lint
make test
make fmt
make up
make down
make logs
make migrate
make seed
make build
```

El agente **NO puede** ejecutar:
```bash
git push --force
git push origin main
git push origin develop
docker system prune -a
rm -rf
kubectl apply -f infra/k8s/prod/
```

### 3.6 Límites de alcance
- Máximo **3 archivos fuera del módulo asignado** por PR. Si necesita más → escalar (ver `AGENTS.md` sección 8).
- Máximo **1 migración nueva** por PR. Si necesita más → dividir la tarjeta.
- No crear archivos nuevos en la raíz del repo sin aprobación.
- No modificar la estructura de carpetas sin aprobación.

---

## 4. Flujo de trabajo con Antigravity

### 4.1 Inicio de tarea
1. Crear rama desde `develop`:
   ```bash
   git checkout develop
   git pull
   git checkout -b feat/<módulo>-<descripción>
   ```
2. Pedirle al agente que lea los archivos de contexto (sección 3.1).
3. Pasarle el prompt con la tarjeta (formato 2.2).

### 4.2 Durante la tarea
- El agente commitea frecuentemente con mensajes siguiendo la convención (`AGENTS.md` sección 5).
- Si el agente pregunta algo → responder con decisión clara o pedirle que espere.
- Si el agente se bloquea → revisar el protocolo de ambigüedad (`AGENTS.md` sección 3).
- Si el agente empieza a tocar archivos fuera de alcance → detenerlo y recordarle las reglas.

### 4.3 Al terminar la tarea
1. El agente corre `make lint && make test && make fmt`.
2. El agente abre PR draft usando `.github/pull_request_template.md`.
3. El agente completa el checklist del PR.
4. El agente **no mergea** — espera review humano.
5. El humano revisa, comenta, aprueba o pide cambios.
6. Si hay cambios → el agente itera en la misma rama.
7. Si todo OK → el humano mergea a `develop`.

### 4.4 Cierre de tarjeta
- Mover tarjeta a **Done** solo después del merge.
- Actualizar `CHANGELOG.md` si aplica (el humano decide).
- Si surgieron tarjetas nuevas (bugs, mejoras) → agregarlas al backlog.

---

## 5. Convenciones específicas del proyecto

### 5.1 Estructura de carpetas del backend
```
backend/app/
├── main.py
├── core/              # config, security, db session
├── models/            # SQLAlchemy models
├── schemas/           # Pydantic schemas
├── api/
│   └── v1/            # routers por módulo
├── services/          # lógica de negocio
├── workers/           # Celery tasks
└── templates/         # HTML para WeasyPrint
    ├── ticket.html
    └── cash_close.html
```

### 5.2 Estructura de carpetas del frontend
```
frontend/src/
├── pages/
│   ├── POS/
│   ├── Dashboard/
│   ├── Inventory/
│   ├── CashSessions/
│   └── Promotions/
├── components/
├── api/               # cliente generado desde OpenAPI
├── hooks/
└── lib/
```

### 5.3 Naming conventions
- **Python**: `snake_case` para variables/funciones, `PascalCase` para clases.
- **TypeScript**: `camelCase` para variables/funciones, `PascalCase` para componentes y tipos.
- **Tablas DB**: `snake_case` plural (`orders`, `order_items`, `cash_sessions`).
- **Columnas DB**: `snake_case` singular (`branch_id`, `created_at`).
- **Endpoints**: `kebab-case` en URLs (`/cash-sessions`, `/order-items`).
- **Variables de entorno**: `UPPER_SNAKE_CASE` (`DATABASE_URL`, `REDIS_URL`).

### 5.4 Endpoints REST — convenciones
- Prefijo `/api/v1/`.
- Recursos en plural (`/orders`, `/products`).
- Acciones como sub-recursos (`/orders/:id/pay`, `/orders/:id/items/:itemId/cancel`).
- Filtros por query string (`?branch_id=1&period=today`).
- Paginación con `?page=1&page_size=20`.
- Respuestas de error con formato consistente:
  ```json
  {
    "error": {
      "code": "ORDER_NOT_FOUND",
      "message": "La orden no existe",
      "request_id": "abc-123"
    }
  }
  ```

### 5.5 Manejo de dinero
- Backend: `Decimal` de Python, nunca `float`.
- DB: `NUMERIC(12,2)`, nunca `REAL`/`DOUBLE`.
- Frontend: manejar como string o number con cuidado; formatear con `Intl.NumberFormat`.
- Cálculos de impuestos/descuentos **siempre** en backend, nunca en frontend.
- Redondeo: `ROUND_HALF_UP` explícito en Python (`decimal.ROUND_HALF_UP`).

### 5.6 Manejo de fechas
- Guardar en UTC en la DB (`TIMESTAMPTZ`).
- Mostrar en timezone de la sucursal (`branches.timezone`).
- `business_date` se calcula con `branches.business_day_cutoff`.
- Todos los reportes agrupan por `business_date`, no por `created_at`/`paid_at`.
- Usar `datetime.now(timezone.utc)` en Python, nunca `datetime.now()` naive.

### 5.7 Multi-tenant
- Toda tabla de negocio tiene `branch_id NOT NULL`.
- Toda query filtra por `branch_id` (además de RLS).
- Tests de aislamiento obligatorios en cada módulo nuevo.
- El `branch_id` sale del JWT, **nunca** de un parámetro de query sin validar.
- `owner` puede ver todas las sucursales; `manager` y `cashier` solo la suya.

### 5.8 Auditoría
- `order_item_edits` es **append-only** — nunca UPDATE ni DELETE.
- Toda cancelación requiere `reason` no vacío.
- Los snapshots (`order_snapshot`, `promotion_snapshot`) son inmutables.
- Si se modifica un precio/nombre de producto, el ticket histórico no se altera.

### 5.9 Transacciones
- Pago + snapshot + encolado de inventario: en una transacción o patrón outbox.
- No hacer llamadas HTTP externas dentro de una transacción de DB.
- Usar `SELECT ... FOR UPDATE` cuando hay riesgo de concurrencia (cierre de caja, descuento de stock).
- Timeout de transacción: máximo 5 segundos.

### 5.10 PDF
- Generación con WeasyPrint desde templates HTML.
- Guardar en MinIO con path `tickets/{branch_id}/{order_id}.pdf`.
- Nunca regenerar un PDF histórico desde datos actuales — leer el snapshot.
- Tamaño de página: 80mm de ancho para térmica.
- Template `cash_close.html` para cierre de caja.

### 5.11 Logs
- `stdout` en formato JSON (para K8s).
- Nunca loggear PII (email, teléfono, dirección) sin enmascarar.
- Nunca loggear tokens ni passwords.
- Incluir `branch_id`, `user_id`, `request_id` en cada log.
- Nivel configurable por env (`LOG_LEVEL`).

### 5.12 Errores
- Errores de negocio → HTTP 4xx con mensaje claro en español.
- Errores técnicos → HTTP 5xx con `request_id` para correlacionar con logs.
- No exponer stack traces en producción.
- Usar excepciones custom (`OrderNotFoundError`, `InsufficientStockError`, etc.).

---

## 6. Lo que el agente NO debe hacer aunque parezca buena idea

- Refactorizar todo el módulo porque vio código feo → crear tarjeta.
- Agregar tests para todo el código existente sin que se lo pidan → crear tarjeta.
- Actualizar dependencias sin aprobación → crear tarjeta.
- Cambiar el schema para "optimizar" → preguntar.
- Implementar features extras no pedidas → crear tarjeta.
- Arreglar bugs fuera de alcance → crear tarjeta.
- Borrar código muerto sin verificar que está muerto.
- Mejorar tests existentes para que pasen con el nuevo código.
- Cambiar el formato de commits para "mejorarlo".
- Reorganizar carpetas sin aprobación.
- Agregar librerías "útiles" que no están en `pyproject.toml`/`package.json`.
- Crear archivos de configuración nuevos sin aprobación.

---

## 7. Escalación a humano

El agente debe detenerse y notificar cuando:
- Conflicto entre `PLAN.md` y la tarjeta.
- Riesgo de seguridad (SQL injection, XSS, secrets).
- Toca lógica de dinero, auth o auditoría sin tests claros.
- Necesita modificar más de 3 archivos fuera del módulo asignado.
- Necesita más de 1 migración nueva.
- Un test lleva más de 2 intentos fallidos de arreglo.
- La tarea le parece mal definida.
- Encuentra un bug que no está en la tarjeta.
- Necesita una dependencia nueva.

**Formato de escalación**:
```
🚨 ESCALACIÓN — se necesita humano

Severidad: [Baja | Media | Alta | Crítica]
Contexto: <qué pasó>
Impacto: <qué puede romperse>
Sugerencia: <qué propongo hacer>
```

---

## 8. Checklist final antes de pedir review

- [ ] Leí `AGENTS.md`, `PLAN.md` y `AGENT_RULES.md`.
- [ ] Leí la tarjeta asignada y sus criterios de aceptación.
- [ ] Rama sale de `develop` actualizada.
- [ ] Un solo PR por tarjeta.
- [ ] `make lint` pasa.
- [ ] `make test` pasa.
- [ ] Tests nuevos para lógica nueva.
- [ ] No toqué archivos de la lista 3.4 (prohibidos).
- [ ] No toqué archivos de la lista 3.3 sin aprobación.
- [ ] No hardcodeé secretos ni `branch_id`.
- [ ] No usé `float` para dinero.
- [ ] No borré físicamente registros de negocio.
- [ ] Auditoría intacta.
- [ ] Documentación actualizada.
- [ ] Commits siguen la convención.
- [ ] PR usa la plantilla.
- [ ] Máximo 3 archivos fuera del módulo asignado.
- [ ] Máximo 1 migración nueva.

---

## 9. Resumen en una línea

> Leer contexto, preguntar si hay duda, codear chico, testear, commitear, pedir review humano. Nunca mergear.