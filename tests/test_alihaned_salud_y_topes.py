"""Pruebas offline para GET /salud, modo prueba (dry_run) y topes diarios/mensuales por proveedor."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
import pytest
from httpx import AsyncClient

from treg import alihaned_guard as guard
from treg import api as A
from treg.config import Settings, get_settings
from treg.infra.db import session_maker
from treg.models import LedgerEntry

CLAVE_MINIMAX_FALSA = "valor-falso-minimax-no-mostrar-001"
CLAVE_FISH_FALSA = "valor-falso-fish-no-mostrar-002"
CLAVE_GEMINI_FALSA = "valor-falso-gemini-no-mostrar-003"
CLAVE_REPLICATE_FALSA = "valor-falso-replicate-no-mostrar-004"
POSTIZ_SECRET_FALSO = "valor-falso-postiz-no-mostrar-005"


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def test_salud_muestra_claves_como_booleanos_sin_filtrar_valores(clients, monkeypatch):
    monkeypatch.setenv("TREG_DRY_RUN", "true")
    monkeypatch.setenv("TREG_PLATFORM_KEY_MINIMAX", CLAVE_MINIMAX_FALSA)
    monkeypatch.setenv("TREG_PLATFORM_KEY_FISHAUDIO", CLAVE_FISH_FALSA)
    monkeypatch.setenv("TREG_PLATFORM_KEY_GOOGLE_AI", CLAVE_GEMINI_FALSA)
    monkeypatch.setenv("TREG_PLATFORM_KEY_REPLICATE", "")
    monkeypatch.setenv("TREG_POSTIZ_CLIENT_ID", "pca_demo")
    monkeypatch.setenv("TREG_POSTIZ_CLIENT_SECRET", POSTIZ_SECRET_FALSO)
    monkeypatch.setenv("TREG_CAP_DAILY_MINIMAX_USD", "1.5")
    monkeypatch.setenv("TREG_CAP_MONTHLY_MINIMAX_USD", "15")
    get_settings.cache_clear()
    try:
        resp = await clients.get("/salud")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["estado"] == "ok"
        assert data["servicio"] == "treg"
        assert data["modo_prueba"] is True
        provs = data["proveedores"]
        assert provs["minimax"]["clave_configurada"] is True
        assert provs["minimax"]["tope_diario_usd"] == 1.5
        assert provs["minimax"]["tope_mensual_usd"] == 15.0
        assert provs["fishaudio"]["clave_configurada"] is True
        assert provs["google-ai"]["clave_configurada"] is True
        assert provs["replicate"]["clave_configurada"] is False
        assert provs["postiz"]["clave_configurada"] is True

        texto = resp.text
        for secreto in (
            CLAVE_MINIMAX_FALSA,
            CLAVE_FISH_FALSA,
            CLAVE_GEMINI_FALSA,
            CLAVE_REPLICATE_FALSA,
            POSTIZ_SECRET_FALSO,
        ):
            if secreto:
                assert secreto not in texto
    finally:
        get_settings.cache_clear()


async def test_dry_run_evita_llamadas_externas_y_mantiene_auth(clients, monkeypatch):
    monkeypatch.setenv("TREG_DRY_RUN", "true")
    monkeypatch.setenv("TREG_PLATFORM_PROVIDERS", "minimax")
    monkeypatch.setenv("TREG_PLATFORM_KEY_MINIMAX", CLAVE_MINIMAX_FALSA)
    get_settings.cache_clear()

    llamadas_upstream = 0

    def upstream_prohibido(_request: httpx.Request) -> httpx.Response:
        nonlocal llamadas_upstream
        llamadas_upstream += 1
        raise AssertionError("No debe llamarse al proveedor externo en modo dry_run")

    try:
        await A.app.state.http.aclose()
        A.app.state.http = AsyncClient(transport=httpx.MockTransport(upstream_prohibido))

        # Sin token debe seguir rechazando con 401.
        r_sin_auth = await clients.post(
            "/call/minimax.voice-gen.speech-2-8-turbo",
            headers={"X-Treg-Token": "token-invalido"},
            json={"model": "speech-2.8-turbo", "text": "Hola"},
        )
        assert r_sin_auth.status_code == 401
        assert llamadas_upstream == 0

        # Con token válido debe simular y devolver 0.0000 sin llamar al proveedor.
        r_ok = await clients.post(
            "/call/minimax.voice-gen.speech-2-8-turbo",
            json={
                "model": "speech-2.8-turbo",
                "text": "Hola prueba",
                "stream": False,
                "output_format": "url",
                "voice_setting": {"voice_id": "English_expressive_narrator", "speed": 1, "vol": 1, "pitch": 0},
            },
        )
        assert r_ok.status_code == 200, r_ok.text
        assert r_ok.headers.get("x-treg-dry-run") == "true"
        body = r_ok.json()
        assert body["dry_run"] is True
        assert body["simulado"] is True
        assert body["proveedor"] == "minimax"
        assert body["costo_real_usd"] == "0.0000"
        assert llamadas_upstream == 0
    finally:
        get_settings.cache_clear()


async def test_topes_diario_y_mensual_por_proveedor_y_aislamiento(clients, monkeypatch):
    ahora = _ahora_utc()
    ayer = ahora - timedelta(days=1)
    # Asegura que 'ayer' siga en el mismo mes cuando es día 1 usando un registro del día.
    mismo_mes_otro_dia = ahora.replace(day=1) if ahora.day > 1 else ahora

    async with session_maker() as db:
        db.add(
            LedgerEntry(
                id="settle-minimax-hoy-001",
                org_id=1,
                kind="settle",
                amount_micro=-1_200_000,  # $1.20 gastado hoy en minimax
                endpoint_id="minimax.voice-gen.speech-2-8-turbo",
                created_at=ahora,
            )
        )
        if mismo_mes_otro_dia.date() != ahora.date() or ayer.month == ahora.month:
            db.add(
                LedgerEntry(
                    id="settle-minimax-mes-002",
                    org_id=1,
                    kind="settle",
                    amount_micro=-2_000_000,  # $2.00 previos este mes en minimax
                    endpoint_id="minimax.video-gen.from_text",
                    created_at=mismo_mes_otro_dia,
                )
            )
        await db.commit()

    # Tope diario superado en minimax ($1.20 >= $1.00) -> rechaza 429.
    cfg_diario = Settings(cap_daily_minimax_usd=1.0, cap_monthly_minimax_usd=50.0)
    async with session_maker() as db:
        with pytest.raises(Exception) as exc_d:
            await guard.verificar_tope_proveedor(db, cfg_diario, "minimax", 100_000, ahora=ahora)
        assert exc_d.value.status_code == 429
        assert exc_d.value.detail["periodo"] == "diario"
        assert exc_d.value.detail["proveedor"] == "minimax"

        # Aislamiento: fishaudio no tiene gasto y sí pasa con tope diario de $1.00.
        await guard.verificar_tope_proveedor(db, cfg_diario, "fishaudio", 100_000, ahora=ahora)

        # Tope mensual superado en minimax ($1.20 + $2.00 = $3.20 > $3.00 o $1.20 + $0.50 > $1.50).
        cfg_mensual = Settings(cap_daily_minimax_usd=20.0, cap_monthly_minimax_usd=1.5)
        with pytest.raises(Exception) as exc_m:
            await guard.verificar_tope_proveedor(db, cfg_mensual, "minimax", 100_000, ahora=ahora)
        assert exc_m.value.status_code == 429
        assert exc_m.value.detail["periodo"] == "mensual"

    # Y vía HTTP en dry_run, el endpoint de minimax también queda bloqueado con 429.
    monkeypatch.setenv("TREG_DRY_RUN", "true")
    monkeypatch.setenv("TREG_PLATFORM_PROVIDERS", "minimax")
    monkeypatch.setenv("TREG_PLATFORM_KEY_MINIMAX", CLAVE_MINIMAX_FALSA)
    monkeypatch.setenv("TREG_CAP_DAILY_MINIMAX_USD", "1.0")
    get_settings.cache_clear()
    try:
        r_bloqueado = await clients.post(
            "/call/minimax.voice-gen.speech-2-8-turbo",
            json={
                "model": "speech-2.8-turbo",
                "text": "No debe pasar",
                "stream": False,
                "output_format": "url",
                "voice_setting": {"voice_id": "English_expressive_narrator", "speed": 1, "vol": 1, "pitch": 0},
            },
        )
        assert r_bloqueado.status_code == 429
        assert r_bloqueado.json()["detail"]["error"] == "provider_spend_cap_exceeded"
        assert r_bloqueado.json()["detail"]["periodo"] == "diario"
    finally:
        get_settings.cache_clear()


def test_parsear_topes_json_valida_formato_y_rechaza_negativos():
    caps = guard.parsear_topes_json('{"gemini": {"daily_usd": 2.5, "monthly_usd": 25}}')
    assert caps["google-ai"] == (2_500_000, 25_000_000)

    with pytest.raises(ValueError):
        guard.parsear_topes_json('{"minimax": {"daily_usd": -1}}')
    with pytest.raises(ValueError):
        guard.parsear_topes_json('no-es-json')
    with pytest.raises(ValueError):
        guard.parsear_topes_json('{"minimax": {"extra": 1}}')
