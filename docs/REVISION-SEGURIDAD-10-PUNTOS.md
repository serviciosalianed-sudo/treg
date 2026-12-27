# Revisión de seguridad de 10 puntos — Treg (`treg`)

> Base: `docs/seguridad/REVISION-SEGURIDAD-10-PUNTOS.md` de FilmyFlow (regla global del dueño, 2026-12-26).  
> Rama revisada: `feat/salud-topes-y-dokploy` (basada en el PR en borrador `#2`, commit `a01f2bc`). Sin fusionar, sin desplegar y sin activar en Factory Video.

| # | Punto | Estado | Evidencia breve |
|---|---|---|---|
| 1 | **Nadie entra sin permiso** | **cumple** | `/call/*` y rutas de equipo exigen `X-Treg-Token` (guardado solo como hash SHA-256) o sesión. `GET /salud` es pulso interno de red y solo devuelve booleanos y topes (nunca claves). En `dry_run` la autenticación se sigue exigiendo (`401`). |
| 2 | **Base de datos cerrada** | **cumple (alcance por `org_id`)** | Treg no usa Supabase RLS: aísla equipos por `org_id` en el servidor y cifra credenciales guardadas con Fernet (`TREG_SECRET_KEY`). `db` no expone puertos al host en `deploy/dokploy/docker-compose.yml`. |
| 3 | **Todo por HTTPS** | **cumple (red interna)** | El compose une `treg` únicamente a `dokploy-network` con alias `treg` (`http://treg:18790`), sin `ports:` ni dominio público. Si en el futuro se publica el panel web, deberá ir detrás de HTTPS en Dokploy/Traefik. |
| 4 | **Formularios validados en el servidor** | **cumple** | Validación Pydantic en `Settings` (incluyendo `TREG_PROVIDER_CAPS_JSON` sin claves extra ni montos negativos), validación estricta de parámetros del catálogo y límite de tamaño del cuerpo HTTP en `routers/call.py`. |
| 5 | **Límite de intentos y de peticiones** | **cumple** | Treg incluye límites por IP/equipo/concurrencia (`ratestore`, `org_flow_control`, `daily_call_cap`) y este PR añade topes diarios y mensuales de gasto por proveedor (`429 provider_spend_cap_exceeded`). |
| 6 | **Administración cerrada aunque se escriba la dirección** | **cumple** | `/admin/*` exige `TREG_ADMIN_TOKEN`; si está vacío, queda cerrado. Admite aislar `/admin/*` en puerto privado con `TREG_ADMIN_PORT`. |
| 7 | **Precios y pagos calculados en el servidor** | **cumple** | El gasto se suma en el servidor desde `LedgerEntry` (`kind='settle'`) y `Hold` abiertos. `deploy/dokploy/docker-compose.yml` arranca con `TREG_DRY_RUN=true` por defecto (no llama APIs de pago ni gasta saldo). |
| 8 | **Archivos subidos: solo lo necesario** | **cumple** | Este PR no añade subida de archivos. Las imágenes subidas en Treg pasan por recodificación con Pillow en `src/treg/infra/imaging.py`. |
| 9 | **Librerías al día** | **no se pudo comprobar** | `pip-audit` no se ejecutó sobre las 81 dependencias de Treg en este entorno (ver `uv.lock`). Nota: `pillow 13.0.0` (compartido con Rea) presenta `CVE-2026-137940` sin parche publicado todavía; confirmar que CI de seguridad corra en GitHub Actions. |
| 10 | **Claves secretas fuera del código y del historial** | **cumple (parcial — clon superficial)** | Escaneo por patrones sobre los archivos añadidos/modificados y el diff completo: **0 claves reales** (los valores ficticios de prueba se renombraron). Treg se clonó con `--depth 1`, así que el historial upstream completo no se escaneó localmente (el repo ya trae `.gitleaks.toml` para CI). |

## Qué arreglar primero / pendientes antes de producción

1. Definir en Dokploy (solo en *Environment*): `TREG_DB_PASSWORD`, `TREG_SECRET_KEY` (respaldarla: si se pierde, las credenciales cifradas no se pueden recuperar), `TREG_SESSION_SECRET`, `TREG_ADMIN_TOKEN` y los topes diarios/mensuales por proveedor.
2. Mantener `TREG_DRY_RUN=true` y **Treg apagada en Factory Video** hasta que el dueño apruebe explícitamente el piloto con gasto acotado.
3. Ejecutar `gitleaks` y `pip-audit` en CI antes de pasar a producción.
