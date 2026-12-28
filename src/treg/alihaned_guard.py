"""Guardias de AliHaNeD para Treg: salud sin secretos, topes por proveedor y modo prueba (dry_run)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from .application.call.types import CallFailure, UpstreamResponse
from .domain.catalog import store as catalog_store
from .models import Hold, LedgerEntry

LOG = logging.getLogger("treg.alihaned_guard")

# Proveedores vigilados por /salud y topes de AliHaNeD.
PROVEEDORES_VIGILADOS: tuple[str, ...] = (
    "minimax",
    "fishaudio",
    "google-ai",
    "replicate",
    "postiz",
)

_ALIAS_PROVEEDOR: dict[str, str] = {
    "minimax": "minimax",
    "fishaudio": "fishaudio",
    "fish_audio": "fishaudio",
    "fish": "fishaudio",
    "google-ai": "google-ai",
    "google_ai": "google-ai",
    "gemini": "google-ai",
    "google": "google-ai",
    "replicate": "replicate",
    "postiz": "postiz",
}

_CAMPOS_TOPE: dict[str, tuple[str, str]] = {
    "minimax": ("cap_daily_minimax_usd", "cap_monthly_minimax_usd"),
    "fishaudio": ("cap_daily_fishaudio_usd", "cap_monthly_fishaudio_usd"),
    "google-ai": ("cap_daily_google_ai_usd", "cap_monthly_google_ai_usd"),
    "replicate": ("cap_daily_replicate_usd", "cap_monthly_replicate_usd"),
    "postiz": ("cap_daily_postiz_usd", "cap_monthly_postiz_usd"),
}


def normalizar_proveedor(nombre: str | None) -> str:
    """Normaliza alias de proveedor (por ejemplo, gemini -> google-ai)."""
    limpio = (nombre or "").strip().lower()
    if not limpio:
        return "desconocido"
    return _ALIAS_PROVEEDOR.get(limpio, limpio)


def inferir_proveedor(provider: str | None, endpoint_id: str | None, tool_name: str | None, upstream_url: str | None) -> str:
    """Determina el proveedor canónico a partir de la resolución de catálogo o del tool propio."""
    if provider:
        return normalizar_proveedor(provider)
    for candidato in (endpoint_id, tool_name):
        if candidato:
            prefijo = candidato.split(".", 1)[0].strip().lower()
            if prefijo in _ALIAS_PROVEEDOR:
                return _ALIAS_PROVEEDOR[prefijo]
    url_l = (upstream_url or "").lower()
    for marca, canonico in (
        ("minimax", "minimax"),
        ("fish.audio", "fishaudio"),
        ("generativelanguage.googleapis.com", "google-ai"),
        ("replicate.com", "replicate"),
        ("postiz", "postiz"),
    ):
        if marca in url_l:
            return canonico
    return "desconocido"


def _usd_a_micro(valor: Any) -> int:
    try:
        dec = Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Monto de tope USD inválido: {valor!r}") from exc
    if dec < 0:
        raise ValueError("Los topes de gasto USD no pueden ser negativos.")
    return int((dec * Decimal(1_000_000)).to_integral_value())


def parsear_topes_json(crudo: str) -> dict[str, tuple[int, int]]:
    """Valida TREG_PROVIDER_CAPS_JSON como {proveedor: {daily_usd, monthly_usd}}."""
    if not (crudo or "").strip():
        return {}
    try:
        datos = json.loads(crudo)
    except ValueError as exc:
        raise ValueError("TREG_PROVIDER_CAPS_JSON debe ser un objeto JSON válido.") from exc
    if not isinstance(datos, dict):
        raise ValueError("TREG_PROVIDER_CAPS_JSON debe ser un objeto JSON.")
    salida: dict[str, tuple[int, int]] = {}
    for prov_raw, conf in datos.items():
        if not isinstance(conf, dict):
            raise ValueError(f"Configuración de tope inválida para {prov_raw!r}.")
        claves_extra = set(conf.keys()) - {"daily_usd", "monthly_usd"}
        if claves_extra:
            raise ValueError(f"Claves no permitidas en tope de {prov_raw!r}: {sorted(claves_extra)}.")
        diario = _usd_a_micro(conf.get("daily_usd", 0))
        mensual = _usd_a_micro(conf.get("monthly_usd", 0))
        salida[normalizar_proveedor(prov_raw)] = (diario, mensual)
    return salida


def limites_proveedor_micro(settings: Any, provider: str) -> tuple[int, int]:
    """Devuelve (tope_diario_micro, tope_mensual_micro) para un proveedor (0 = sin tope)."""
    canon = normalizar_proveedor(provider)
    diario_env = 0
    mensual_env = 0
    if canon in _CAMPOS_TOPE:
        campo_d, campo_m = _CAMPOS_TOPE[canon]
        diario_env = _usd_a_micro(getattr(settings, campo_d, 0.0))
        mensual_env = _usd_a_micro(getattr(settings, campo_m, 0.0))

    json_caps = parsear_topes_json(getattr(settings, "provider_caps_json", ""))
    diario_json, mensual_json = json_caps.get(canon, (0, 0))

    diario_global = _usd_a_micro(getattr(settings, "provider_daily_cap_usd", 0.0))
    mensual_global = _usd_a_micro(getattr(settings, "provider_monthly_cap_usd", 0.0))

    diario = diario_env or diario_json or diario_global
    mensual = mensual_env or mensual_json or mensual_global
    return diario, mensual


def _clave_configurada_para(settings: Any, proveedor: str) -> bool:
    if proveedor == "minimax":
        return bool(getattr(settings, "platform_key_minimax", ""))
    if proveedor == "fishaudio":
        return bool(getattr(settings, "platform_key_fishaudio", ""))
    if proveedor == "google-ai":
        return bool(getattr(settings, "platform_key_google_ai", ""))
    if proveedor == "replicate":
        return bool(getattr(settings, "platform_key_replicate", ""))
    if proveedor == "postiz":
        return bool(
            getattr(settings, "postiz_client_id", "")
            and getattr(settings, "postiz_client_secret", "")
        )
    return False


def estado_salud(settings: Any) -> dict[str, Any]:
    """Construye la respuesta de GET /salud sin mostrar ninguna clave."""
    proveedores: dict[str, dict[str, Any]] = {}
    for prov in PROVEEDORES_VIGILADOS:
        diario_m, mensual_m = limites_proveedor_micro(settings, prov)
        proveedores[prov] = {
            "clave_configurada": _clave_configurada_para(settings, prov),
            "tope_diario_usd": round(diario_m / 1_000_000, 4),
            "tope_mensual_usd": round(mensual_m / 1_000_000, 4),
        }

    conocidos = {"minimax", "fishaudio", "google_ai", "replicate"}
    otros: list[str] = []
    for nombre in sorted(dir(settings)):
        if not nombre.startswith("platform_key_"):
            continue
        sufijo = nombre[len("platform_key_"):]
        if sufijo in conocidos:
            continue
        valor = getattr(settings, nombre, None)
        if isinstance(valor, str) and valor.strip():
            otros.append(sufijo)

    return {
        "estado": "ok",
        "servicio": "treg",
        "modo_prueba": bool(getattr(settings, "dry_run", False)),
        "proveedores": proveedores,
        "otros_proveedores_con_clave": otros,
        "topes_globales_usd": {
            "diario": round(_usd_a_micro(getattr(settings, "provider_daily_cap_usd", 0.0)) / 1_000_000, 4),
            "mensual": round(_usd_a_micro(getattr(settings, "provider_monthly_cap_usd", 0.0)) / 1_000_000, 4),
        },
    }


def _endpoint_es_de_proveedor(endpoint_id: str | None, provider_canon: str) -> bool:
    if not endpoint_id:
        return False
    try:
        cat = catalog_store.load()
        row = cat.by_id.get(endpoint_id)
        if row and row.get("provider"):
            return normalizar_proveedor(row.get("provider")) == provider_canon
    except Exception:  # noqa: BLE001 - fallback al prefijo si el catálogo no está disponible
        pass
    prefijo = endpoint_id.split(".", 1)[0].strip().lower()
    return normalizar_proveedor(prefijo) == provider_canon


async def gasto_proveedor_micro(
    db: AsyncSession,
    provider: str,
    *,
    ahora: datetime | None = None,
) -> tuple[int, int]:
    """Calcula (gasto_dia_micro, gasto_mes_micro) usando LedgerEntry (settle) + Holds abiertos."""
    canon = normalizar_proveedor(provider)
    ts = ahora or datetime.now(timezone.utc).replace(tzinfo=None)
    inicio_dia = ts.replace(hour=0, minute=0, second=0, microsecond=0)
    inicio_mes = ts.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    settles = (
        await db.execute(
            select(LedgerEntry.endpoint_id, LedgerEntry.amount_micro, LedgerEntry.created_at).where(
                LedgerEntry.kind == "settle",
                LedgerEntry.created_at >= inicio_mes,
            )
        )
    ).all()

    gasto_dia = 0
    gasto_mes = 0
    for ep_id, amount_micro, created_at in settles:
        if not _endpoint_es_de_proveedor(ep_id, canon):
            continue
        # En LedgerEntry, los asentamientos ('settle') se guardan con signo negativo.
        costo = abs(int(amount_micro or 0))
        gasto_mes += costo
        if created_at and created_at >= inicio_dia:
            gasto_dia += costo

    holds = (
        await db.execute(
            select(Hold.endpoint_id, Hold.amount_micro, Hold.created_at).where(
                Hold.allowance == False,  # noqa: E712
                Hold.created_at >= inicio_mes,
            )
        )
    ).all()
    for ep_id, amount_micro, created_at in holds:
        if not _endpoint_es_de_proveedor(ep_id, canon):
            continue
        monto = max(0, int(amount_micro or 0))
        gasto_mes += monto
        if created_at and created_at >= inicio_dia:
            gasto_dia += monto

    return gasto_dia, gasto_mes


async def verificar_tope_proveedor(
    db: AsyncSession,
    settings: Any,
    provider: str,
    estimated_cost_micro: int,
    *,
    ahora: datetime | None = None,
) -> None:
    """Rechaza con 429 si la llamada excede el tope diario o mensual configurado del proveedor."""
    canon = normalizar_proveedor(provider)
    tope_diario, tope_mensual = limites_proveedor_micro(settings, canon)
    if tope_diario <= 0 and tope_mensual <= 0:
        return

    estimado = max(0, int(estimated_cost_micro or 0))
    gasto_dia, gasto_mes = await gasto_proveedor_micro(db, canon, ahora=ahora)

    for periodo, gastado, tope in (
        ("diario", gasto_dia, tope_diario),
        ("mensual", gasto_mes, tope_mensual),
    ):
        if tope <= 0:
            continue
        if gastado + estimado > tope or (estimado == 0 and gastado >= tope):
            gastado_usd = f"{gastado / 1_000_000:.4f}"
            estimado_usd = f"{estimado / 1_000_000:.4f}"
            tope_usd = f"{tope / 1_000_000:.4f}"
            LOG.warning(
                "Tope %s alcanzado para proveedor=%s gastado_usd=%s estimado_usd=%s tope_usd=%s",
                periodo,
                canon,
                gastado_usd,
                estimado_usd,
                tope_usd,
            )
            raise CallFailure(
                "provider_spend_cap_exceeded",
                status_code=429,
                detail={
                    "error": "provider_spend_cap_exceeded",
                    "proveedor": canon,
                    "periodo": periodo,
                    "gastado_usd": gastado_usd,
                    "estimado_usd": estimado_usd,
                    "tope_usd": tope_usd,
                    "message": (
                        f"Petición rechazada: se superó el tope {periodo} de {canon} "
                        f"(${gastado_usd} + ${estimado_usd} > ${tope_usd} USD)."
                    ),
                },
            )


def respuesta_modo_prueba(
    *,
    provider: str,
    endpoint_id: str,
    method: str,
    estimated_cost_micro: int,
) -> UpstreamResponse:
    """Devuelve una respuesta simulada sin llamar al proveedor externo ni gastar dinero."""
    canon = normalizar_proveedor(provider)
    cuerpo = json.dumps(
        {
            "dry_run": True,
            "simulado": True,
            "proveedor": canon,
            "endpoint_id": endpoint_id,
            "metodo": method,
            "costo_estimado_usd": f"{max(0, int(estimated_cost_micro or 0)) / 1_000_000:.4f}",
            "costo_real_usd": "0.0000",
            "mensaje": "Modo de prueba activo (TREG_DRY_RUN=true): no se realizó ninguna llamada de pago.",
        },
        ensure_ascii=False,
    ).encode("utf-8")

    async def _body():
        yield cuerpo

    async def _close() -> None:
        return None

    headers = (
        (b"content-type", b"application/json"),
        (b"content-length", str(len(cuerpo)).encode("ascii")),
        (b"x-treg-dry-run", b"true"),
    )
    return UpstreamResponse(status=200, raw_headers=headers, body_stream=_body(), close=_close)
