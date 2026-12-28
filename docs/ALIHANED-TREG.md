# Treg — Pasarela interna de proveedores para AliHaNeD

Documentación operativa de **Treg** dentro del proyecto Dokploy **ESTUDIO CREATIVO ALIHANED**.

> **Estado:** No activada en Factory Video. Todas las llamadas de pago están deshabilitadas por defecto en Dokploy mediante `TREG_DRY_RUN=true`.

## Licencia

- **`tools-registry License` — Apache License 2.0 con términos adicionales** (`LICENSE`, Copyright © 2026 Superdesign Dev Pty Ltd).
- **Qué permite:** uso, modificación y autoalojamiento comercial **dentro de la propia organización** (AliHaNeD).
- **Qué prohíbe:** redistribuirlo o exponerlo a terceros como servicio hospedado/SaaS, registro administrado o componente de un producto vendido/licenciado a terceros sin autorización previa por escrito (`dev@treg.to`).

## Dirección interna (sin dominio público)

- Red Docker: `dokploy-network` (externa)
- Alias: `treg`
- Puerto interno: `18790`
- URL interna: **`http://treg:18790`**
  - Pulso de salud: `GET http://treg:18790/salud`
  - Metadatos públicos: `GET http://treg:18790/meta`
  - Proxy de llamadas: `ANY http://treg:18790/call/{endpoint_id_o_url}`

## Autenticación

- **Llamadas al proxy (`/call/*`) y endpoints del equipo:** cabecera `X-Treg-Token: <token_de_miembro_o_agente>` (se almacena solo su hash SHA-256 en la base de datos).
- **Rutas de administración (`/admin/*`):** cabecera bearer con `TREG_ADMIN_TOKEN`. Si está vacío, `/admin/*` permanece cerrado.
- **Pulso interno (`GET /salud`):** sin token para chequeos de Dokploy/Filmy Flow; **nunca devuelve claves, fragmentos ni hashes**, solo booleanos (`clave_configurada: true|false`) y límites configurados.
- **Credenciales de proveedores:** se guardan cifradas con Fernet (`TREG_SECRET_KEY`) o se inyectan desde variables `TREG_PLATFORM_KEY_*`; el cliente nunca recibe la clave del proveedor.

## Endpoints principales de Treg

| Método y ruta | Uso | Autenticación |
|---|---|---|
| `GET /salud` | Estado del servicio, `modo_prueba`, qué proveedores clave tienen clave configurada (sin valores) y topes configurados | No (solo red interna) |
| `GET /meta` | Metadatos del despliegue (versión, OAuth habilitado, proveedores pausados) | No |
| `ANY /call/{rest}` | Proxy fiel hacia un endpoint del catálogo (`<id>` o `<proveedor>/<path>`) o una herramienta propia | `X-Treg-Token` (o sesión) |
| `GET /calls`, `GET /calls/{call_ref}` | Auditoría de llamadas del equipo | `X-Treg-Token` |
| `GET /catalog/endpoints/{id}/access` | Estado de acceso a un endpoint del catálogo | `X-Treg-Token` |
| `/orgs/*`, `/tools/*`, `/secrets/*`, `/connections/*` | Gestión de equipos, herramientas, secretos y OAuth | `X-Treg-Token` / sesión |
| `/admin/*` | Super-administración entre equipos (cerrado si `TREG_ADMIN_TOKEN` está vacío) | `TREG_ADMIN_TOKEN` |

## Endpoints por proveedor vigilado (catálogo)

### MiniMax (`minimax`) — 10 endpoints
| Método y ruta upstream | ID de catálogo | Capacidad |
|---|---|---|
| `POST /v1/video_generation` | `minimax.video-gen.from_text` | `video-gen.hailuo.from_text` |
| `POST /v1/video_generation` | `minimax.video-gen.from_image` | `video-gen.hailuo.from_image` |
| `GET /v1/query/video_generation` | `minimax.video-gen.task.status` | `video-gen.task.status` |
| `GET /v1/files/retrieve` | `minimax.video-gen.result.retrieve` | `video-gen.result.retrieve` |
| `POST /v2/video_generation` | `minimax.video-gen.h3.generate` | `video-gen.h3.generate` |
| `GET /v2/query/video_generation/{task_id}` | `minimax.video-gen.v2.task.status` | `video-gen.task.status` |
| `POST /v1/image_generation` | `minimax.image-gen.from_text` | `image-gen.image-01.from_text` |
| `POST /v1/t2a_v2` | `minimax.voice-gen.speech-2-8-hd` | `voice-gen.speech-2-8-hd.generate` |
| `POST /v1/t2a_v2` | `minimax.voice-gen.speech-2-8-turbo` | `voice-gen.speech-2-8-turbo.generate` |
| `POST /v1/get_voice` | `minimax.voice-gen.voices.list` | `voice-gen.voices.list` |

### Fish Audio (`fishaudio`) — 6 endpoints
| Método y ruta upstream | ID de catálogo | Capacidad |
|---|---|---|
| `POST /v1/tts` | `fishaudio.tts.s2-1-pro` | `voice-gen.fishaudio.s2-1-pro.generate` |
| `POST /model` | `fishaudio.voices.create` | `voice-gen.private-voices.create` |
| `GET /model` | `fishaudio.voices.list` | `voice-gen.private-voices.list` |
| `GET /model` | `fishaudio.voices.discover` | `voice-gen.voices.list` |
| `PATCH /model/{id}` | `fishaudio.voices.update` | `voice-gen.private-voices.update` |
| `DELETE /model/{id}` | `fishaudio.voices.delete` | `voice-gen.private-voices.delete` |

### Gemini / Google AI (`google-ai`) — 8 endpoints
| Método y ruta upstream | ID de catálogo | Capacidad |
|---|---|---|
| `POST /models/{model}:generateContent` | `google-ai.image-gen.gemini-3-pro-image` | `image-gen.gemini-3-pro-image.generate` |
| `POST /models/{model}:generateContent` | `google-ai.image-gen.gemini-3-1-flash-image` | `image-gen.gemini-3-1-flash-image.generate` |
| `POST /models/{model}:generateContent` | `google-ai.image-gen.gemini-3-1-flash-lite-image` | `image-gen.gemini-3-1-flash-lite-image.generate` |
| `POST /models/{model}:generateContent` | `google-ai.voice-gen.gemini-3-8-flash-tts` | `voice-gen.gemini-3-8-flash-tts.generate` |
| `POST /models/{model}:generateContent` | `google-ai.voice-gen.gemini-3-8-flash-lite-tts` | `voice-gen.gemini-3-8-flash-lite-tts.generate` |
| `POST /models/{model}:generateContent` | `google-ai.music-gen.lyria-3-5` | `music-gen.lyria-3-5.generate` |
| `POST /models/{model}:generateContent` | `google-ai.music-gen.lyria-3-clip` | `music-gen.lyria-3-clip.generate` |
| `POST /models/{model}:generateContent` | `google-ai.video-understand.gemini-3-8-flash` | `video-understand.gemini-3-8-flash.generate` |

### Replicate (`replicate`) — 8 principales + 124 extendidos
Principales (`src/treg/catalog/replicate.yaml`):
- `POST /models/black-forest-labs/flux-schnell/predictions` (`replicate.image-gen.flux-schnell`)
- `POST /models/bytedance/seedance-1-lite/predictions` (`replicate.video-gen.seedance-1-lite`)
- `POST /models/google/veo-3.1-fast/predictions` (`replicate.video-gen.veo-3.1-fast`)
- `GET /predictions/{id}` (`replicate.predictions.get`)
- `POST /models/google/nano-banana-pro/predictions` (`replicate.image-gen.nano-banana-pro`)
- `POST /models/openai/gpt-image-2/predictions` (`replicate.image-gen.gpt-image-2`)
- `POST /models/openai/gpt-image-2.5-flare/predictions` (`replicate.image-gen.gpt-image-2-5-flare`)
- `POST /models/openai/gpt-image-2.5-sunburst/predictions` (`replicate.image-gen.gpt-image-2-5-sunburst`)

Además, `src/treg/catalog/replicate.extended.yaml` cataloga 124 modelos adicionales (`replicate.x.*`).

### Postiz (`postiz`) — 14 endpoints
| Método y ruta upstream | ID de catálogo | Capacidad |
|---|---|---|
| `GET /me` | `postiz.postiz.workspace.detail` | `postiz.workspace.detail` |
| `GET /integrations` | `postiz.postiz.channels.list` | `postiz.channels.list` |
| `GET /groups` | `postiz.postiz.groups.list` | `postiz.groups.list` |
| `GET /integration-settings/{id}` | `postiz.postiz.channel.settings` | `postiz.channel.settings` |
| `POST /integration-trigger/{id}` | `postiz.postiz.channel.tool.run` | `postiz.channel.tool.run` |
| `POST /integrations/connect` | `postiz.postiz.channel.connect` | `postiz.channel.connect` |
| `GET /find-slot/{id}` | `postiz.postiz.slot.find` | `postiz.slot.find` |
| `GET /posts` | `postiz.postiz.posts.list` | `postiz.posts.list` |
| `POST /posts` | `postiz.postiz.post.create` | `postiz.post.create` |
| `DELETE /posts/{id}` | `postiz.postiz.post.delete` | `postiz.post.delete` |
| `GET /analytics/{integration}` | `postiz.postiz.channel.insights` | `postiz.channel.insights` |
| `GET /analytics/post/{postId}` | `postiz.postiz.post.insights` | `postiz.post.insights` |
| `POST /upload-from-url` | `postiz.postiz.media.upload` | `postiz.media.upload` |
| `GET /media` | `postiz.postiz.media.list` | `postiz.media.list` |

> Nota: `postiz.yaml` exige conexión a un workspace de Postiz; la publicación final en Filmy Flow siempre requiere aprobación humana del dueño.

## Topes de gasto y modo de prueba (`src/treg/alihaned_guard.py`)

- **Modo de prueba (`TREG_DRY_RUN=true`):** por defecto en `deploy/dokploy/docker-compose.yml`. Intercepta toda llamada en `/call/*` **antes** de reservar saldo, abrir credenciales o enviar tráfico HTTP externo. Devuelve `200` con `dry_run: true`, `simulado: true`, `costo_real_usd: "0.0000"` y cabecera `X-Treg-Dry-Run: true`. La autenticación y los topes **sí se siguen validando**.
- **Topes diarios y mensuales por proveedor (UTC):**
  - El gasto se calcula desde `LedgerEntry` (`kind = 'settle'`) y `Hold` abiertos (`allowance = false`), persistente entre reinicios.
  - Prioridad de resolución del tope:
    1. Variable específica del proveedor (`TREG_CAP_DAILY_<PROV>_USD`, `TREG_CAP_MONTHLY_<PROV>_USD`).
    2. Entrada del proveedor en `TREG_PROVIDER_CAPS_JSON` (`{"minimax": {"daily_usd": 2, "monthly_usd": 20}}`).
    3. Tope global (`TREG_PROVIDER_DAILY_CAP_USD`, `TREG_PROVIDER_MONTHLY_CAP_USD`).
  - `0` = sin tope configurado para ese periodo.
  - Si `gastado + estimado > tope` (o `gastado >= tope`), se rechaza con HTTP **`429`** (`error: "provider_spend_cap_exceeded"`), se registra un aviso `WARNING` en logs (sin secretos) y **no se llama al proveedor**.

## Variables de entorno (solo nombres)

**Base / despliegue:** `PORT`, `TREG_DB_PASSWORD`, `TREG_DATABASE_URL`, `TREG_SECRET_KEY`, `TREG_SESSION_SECRET`, `TREG_PUBLIC_URL`, `TREG_ADMIN_TOKEN`, `TREG_DRY_RUN`.

**Proveedores:** `TREG_PLATFORM_PROVIDERS`, `TREG_PLATFORM_KEY_MINIMAX`, `TREG_PLATFORM_KEY_FISHAUDIO`, `TREG_PLATFORM_FISHAUDIO_WORKSPACE_ID`, `TREG_PLATFORM_KEY_GOOGLE_AI`, `TREG_PLATFORM_KEY_REPLICATE`, `TREG_POSTIZ_CLIENT_ID`, `TREG_POSTIZ_CLIENT_SECRET`.

**Topes de gasto:** `TREG_PROVIDER_DAILY_CAP_USD`, `TREG_PROVIDER_MONTHLY_CAP_USD`, `TREG_CAP_DAILY_MINIMAX_USD`, `TREG_CAP_MONTHLY_MINIMAX_USD`, `TREG_CAP_DAILY_FISHAUDIO_USD`, `TREG_CAP_MONTHLY_FISHAUDIO_USD`, `TREG_CAP_DAILY_GOOGLE_AI_USD`, `TREG_CAP_MONTHLY_GOOGLE_AI_USD`, `TREG_CAP_DAILY_REPLICATE_USD`, `TREG_CAP_MONTHLY_REPLICATE_USD`, `TREG_CAP_DAILY_POSTIZ_USD`, `TREG_CAP_MONTHLY_POSTIZ_USD`, `TREG_PROVIDER_CAPS_JSON`.

**Inicio de sesión opcional (solo si se activa el panel):** `TREG_GITHUB_CLIENT_ID`, `TREG_GITHUB_CLIENT_SECRET`, `TREG_GOOGLE_CLIENT_ID`, `TREG_GOOGLE_CLIENT_SECRET`, `TREG_RESEND_API_KEY`, `TREG_EMAIL_FROM`.
