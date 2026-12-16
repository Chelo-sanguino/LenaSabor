## Descripción
<!-- Qué hace este PR y qué tarjeta del PLAN.md resuelve -->

Tarjeta: #

## Checklist (AGENT_RULES.md)
- [ ] Leí `AGENTS.md`, `PLAN.md` y `AGENT_RULES.md`.
- [ ] Rama creada desde `develop` actualizada.
- [ ] Un solo PR por tarjeta.
- [ ] `ruff check`, `mypy` y `pytest` pasan.
- [ ] `npm run lint` y `npm run build` pasan.
- [ ] Tests nuevos cubren la lógica de negocio nueva.
- [ ] No toqué archivos prohibidos (`.env`, `AGENTS.md`, `PLAN.md`, `AGENT_RULES.md`, `infra/k8s/prod/*`).
- [ ] No hardcodeé secretos ni `branch_id`.
- [ ] No usé `float` para dinero (`Decimal` / `NUMERIC(12,2)`).
- [ ] No borré físicamente registros de negocio.
- [ ] Auditoría intacta.
