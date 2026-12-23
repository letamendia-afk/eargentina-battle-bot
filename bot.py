import os
import re
import html
import asyncio
from functools import partial
from datetime import datetime, timedelta, timezone

import psycopg
import requests

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes


# ============================================================
# CONFIGURACIÓN GENERAL
# ============================================================

EREPUBLIK_BASE_URL = "https://www.erepublik.com"
MONITORED_COUNTRY_ID = int(os.getenv("MONITORED_COUNTRY_ID", "27"))
BATTLE_ID_TEST = 931103
DEFAULT_MONITOR_INTERVAL_SECONDS = 300
LEGACY_DEFAULT_MONITOR_INTERVAL_SECONDS = 60
MIN_MONITOR_INTERVAL_SECONDS = 30
MAX_MONITOR_INTERVAL_SECONDS = 3600
MONITOR_CONFIG_REFRESH_SECONDS = 30
GENERAL_SCORE_ALERT_THRESHOLDS = (50, 100, 130)
BATTLE_WINNING_SCORE = 150
GENERAL_SCORE_ERROR_MARKER = "🔴"
DIVISION_ERROR_MARKER = "⚠️"
OBJETIVO_TEXTO_DIFUSION = 280
MAX_TEXTO_DIFUSION = 500
LIMITE_VACIAS_POR_HORA = 5
VENTANA_VACIAS = timedelta(hours=1)
HORA_ARGENTINA = timezone(timedelta(hours=-3))

DIVISIONES = {
    3: "D3",
    4: "D4",
    11: "A",
}

DIVISIONES_ALIAS = {
    "3": 3,
    "d3": 3,
    "4": 4,
    "d4": 4,
    "11": 11,
    "a": 11,
    "air": 11,
    "aire": 11,
}

DB_TO_APP_RULE = {
    "DEFENDER": "DEFENSOR",
    "ATTACKER": "ATACANTE",
}

APP_TO_DB_RULE = {
    "DEFENSOR": "DEFENDER",
    "ATACANTE": "ATTACKER",
}

REGLAS_ORDEN = {
    "DEFENSOR": "DEFENSOR",
    "DEFENDER": "DEFENSOR",
    "DEF": "DEFENSOR",
    "ATACANTE": "ATACANTE",
    "ATTACKER": "ATACANTE",
    "ATAQUE": "ATACANTE",
    "ATTACK": "ATACANTE",
}


# ============================================================
# PAÍSES
# ============================================================

PAISES = {
    167: "Albania", 27: "Argentina", 169: "Armenia", 50: "Australia",
    33: "Austria", 83: "Belarus", 32: "Belgium", 76: "Bolivia",
    69: "Bosnia-Herzegovina", 9: "Brazil", 42: "Bulgaria", 23: "Canada",
    64: "Chile", 14: "China", 78: "Colombia", 63: "Croatia", 171: "Cuba",
    82: "Cyprus", 34: "Czech Republic", 55: "Denmark", 165: "Egypt",
    70: "Estonia", 39: "Finland", 11: "France", 168: "Georgia",
    12: "Germany", 44: "Greece", 13: "Hungary", 48: "India",
    49: "Indonesia", 56: "Iran", 54: "Ireland", 58: "Israel", 10: "Italy",
    45: "Japan", 71: "Latvia", 72: "Lithuania", 66: "Malaysia",
    26: "Mexico", 80: "Montenegro", 31: "Netherlands", 84: "New Zealand",
    170: "Nigeria", 73: "North Korea", 79: "North Macedonia", 37: "Norway",
    57: "Pakistan", 75: "Paraguay", 77: "Peru", 67: "Philippines",
    35: "Poland", 53: "Portugal", 81: "Republic of China Taiwan",
    52: "Republic of Moldova", 1: "Romania", 41: "Russia",
    164: "Saudi Arabia", 65: "Serbia", 68: "Singapore", 36: "Slovakia",
    61: "Slovenia", 51: "South Africa", 47: "South Korea", 15: "Spain",
    38: "Sweden", 30: "Switzerland", 59: "Thailand", 43: "Turkey",
    40: "Ukraine", 166: "United Arab Emirates", 29: "United Kingdom",
    74: "Uruguay", 24: "USA", 28: "Venezuela",
}

BANDERAS_PAIS = {
    1: "🇷🇴", 9: "🇧🇷", 10: "🇮🇹", 11: "🇫🇷", 12: "🇩🇪",
    13: "🇭🇺", 14: "🇨🇳", 15: "🇪🇸", 23: "🇨🇦", 24: "🇺🇸",
    26: "🇲🇽", 27: "🇦🇷", 28: "🇻🇪", 29: "🇬🇧", 30: "🇨🇭",
    31: "🇳🇱", 32: "🇧🇪", 33: "🇦🇹", 34: "🇨🇿", 35: "🇵🇱",
    36: "🇸🇰", 37: "🇳🇴", 38: "🇸🇪", 39: "🇫🇮", 40: "🇺🇦",
    41: "🇷🇺", 42: "🇧🇬", 43: "🇹🇷", 44: "🇬🇷", 45: "🇯🇵",
    47: "🇰🇷", 48: "🇮🇳", 49: "🇮🇩", 50: "🇦🇺", 51: "🇿🇦",
    52: "🇲🇩", 53: "🇵🇹", 54: "🇮🇪", 55: "🇩🇰", 56: "🇮🇷",
    57: "🇵🇰", 58: "🇮🇱", 59: "🇹🇭", 61: "🇸🇮", 63: "🇭🇷",
    64: "🇨🇱", 65: "🇷🇸", 66: "🇲🇾", 67: "🇵🇭", 68: "🇸🇬",
    69: "🇧🇦", 70: "🇪🇪", 71: "🇱🇻", 72: "🇱🇹", 73: "🇰🇵",
    74: "🇺🇾", 75: "🇵🇾", 76: "🇧🇴", 77: "🇵🇪", 78: "🇨🇴",
    79: "🇲🇰", 80: "🇲🇪", 81: "🇹🇼", 82: "🇨🇾", 83: "🇧🇾",
    84: "🇳🇿", 164: "🇸🇦", 165: "🇪🇬", 166: "🇦🇪", 167: "🇦🇱",
    168: "🇬🇪", 169: "🇦🇲", 170: "🇳🇬", 171: "🇨🇺",
}


# ============================================================
# UTILIDADES
# ============================================================

def normalizar_texto(texto):
    return (
        texto.lower()
        .strip()
        .replace("-", " ")
        .replace("_", " ")
    )


def buscar_country_id(nombre):
    buscado = normalizar_texto(nombre)
    for country_id, country_name in PAISES.items():
        if normalizar_texto(country_name) == buscado:
            return country_id
    return None


def nombre_pais(country_id):
    return PAISES.get(int(country_id), f"País {country_id}")


def bandera_pais(country_id):
    return BANDERAS_PAIS.get(int(country_id), "🏳️")


def formatear_porcentaje(valor):
    if abs(valor - round(valor)) < 0.005:
        return str(int(round(valor)))
    return f"{valor:.1f}"


def formatear_score(valor):
    try:
        valor_float = float(valor)
        if valor_float.is_integer():
            return str(int(valor_float))
        return f"{valor_float:.1f}"
    except (TypeError, ValueError):
        return "?"


def formatear_intervalo(segundos):
    segundos = int(segundos)
    if segundos % 60 == 0:
        minutos = segundos // 60
        if minutos == 1:
            return "1 minuto"
        return f"{minutos} minutos"
    if segundos == 1:
        return "1 segundo"
    return f"{segundos} segundos"


def valor_bool(texto, default=False):
    if texto is None:
        return default
    return str(texto).strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


def fila_a_monitor(row):
    return {
        "id": int(row[0]),
        "erepublik_country_id": int(row[1]),
        "name": str(row[2]),
        "telegram_command": str(row[3]),
    }


def obtener_monitor_por_id(monitor_id):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    id,
                    erepublik_country_id,
                    name,
                    telegram_command
                FROM monitored_countries
                WHERE id = %s
                  AND active = TRUE
                LIMIT 1
                """,
                (int(monitor_id),),
            )
            row = cur.fetchone()
    return fila_a_monitor(row) if row else None


def obtener_monitor_por_country_id(country_id):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    id,
                    erepublik_country_id,
                    name,
                    telegram_command
                FROM monitored_countries
                WHERE erepublik_country_id = %s
                  AND active = TRUE
                LIMIT 1
                """,
                (int(country_id),),
            )
            row = cur.fetchone()
    return fila_a_monitor(row) if row else None


def obtener_monitores_activos():
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    id,
                    erepublik_country_id,
                    name,
                    telegram_command
                FROM monitored_countries
                WHERE active = TRUE
                ORDER BY name, erepublik_country_id
                """
            )
            return [fila_a_monitor(row) for row in cur.fetchall()]


def obtener_monitor_por_alias(alias):
    alias_normalizado = normalizar_texto(alias).replace(" ", "")

    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    id,
                    erepublik_country_id,
                    name,
                    telegram_command
                FROM monitored_countries
                WHERE active = TRUE
                """
            )
            for row in cur.fetchall():
                monitor = fila_a_monitor(row)
                if normalizar_texto(monitor["telegram_command"]).replace(" ", "") == alias_normalizado:
                    return monitor
                if normalizar_texto(monitor["name"]).replace(" ", "") == alias_normalizado:
                    return monitor

    return None


def resolver_pais_orden(texto):
    """Resuelve un rival por nombre o por ID de eRepublik."""
    texto_limpio = str(texto).strip()
    if texto_limpio.isdigit():
        country_id = int(texto_limpio)
        return country_id if country_id in PAISES else None
    return buscar_country_id(texto_limpio)


def normalizar_regla_orden(texto):
    """Acepta las formas más comunes y devuelve el nombre de la app."""
    if texto is None:
        return None
    return REGLAS_ORDEN.get(normalizar_texto(texto).upper())


def obtener_monitor_predeterminado():
    monitor = obtener_monitor_por_country_id(MONITORED_COUNTRY_ID)
    if monitor:
        return monitor

    monitores = obtener_monitores_activos()
    if monitores:
        return monitores[0]

    raise ValueError("No hay países monitoreados activos en monitored_countries")


def obtener_preferencia_chat(chat_id):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT monitored_country_id
                FROM chat_country_preferences
                WHERE chat_id = %s
                LIMIT 1
                """,
                (int(chat_id),),
            )
            row = cur.fetchone()

    if row is None:
        return None

    return obtener_monitor_por_id(row[0])


def guardar_preferencia_chat(chat_id, monitor_id):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO chat_country_preferences (
                    chat_id,
                    monitored_country_id,
                    updated_at
                )
                VALUES (%s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (chat_id)
                DO UPDATE SET
                    monitored_country_id = EXCLUDED.monitored_country_id,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (int(chat_id), int(monitor_id)),
            )


def borrar_preferencia_chat(chat_id):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM chat_country_preferences
                WHERE chat_id = %s
                """,
                (int(chat_id),),
            )


def resolver_monitor_por_texto(texto):
    if texto is None:
        return None

    texto_limpio = str(texto).strip()
    if not texto_limpio:
        return None

    if texto_limpio.isdigit():
        numero = int(texto_limpio)
        monitor = obtener_monitor_por_id(numero)
        if monitor:
            return monitor
        monitor = obtener_monitor_por_country_id(numero)
        if monitor:
            return monitor

    pais_id = buscar_country_id(texto_limpio)
    if pais_id is not None:
        monitor = obtener_monitor_por_country_id(pais_id)
        if monitor:
            return monitor

    monitor = obtener_monitor_por_alias(texto_limpio)
    if monitor:
        return monitor

    return None


def resolver_monitor_contexto(update, context=None):
    if update and update.effective_chat:
        preferido = obtener_preferencia_chat(update.effective_chat.id)
        if preferido:
            return preferido

    return obtener_monitor_predeterminado()


def obtener_monitor_actual():
    return obtener_monitor_predeterminado()


# ============================================================
# POSTGRESQL
# ============================================================

def obtener_database_url():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise ValueError("No se encontró DATABASE_URL")
    return database_url.strip()


def conectar_db():
    return psycopg.connect(
        obtener_database_url(),
        connect_timeout=10,
    )


def asegurar_esquema_monitor():
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_country_preferences (
                    chat_id BIGINT PRIMARY KEY,
                    monitored_country_id BIGINT NOT NULL
                        REFERENCES monitored_countries(id)
                        ON DELETE CASCADE,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS monitor_alert_state (
                    monitored_country_id BIGINT NOT NULL
                        REFERENCES monitored_countries(id)
                        ON DELETE CASCADE,
                    battle_id BIGINT NOT NULL,
                    status_signature TEXT NOT NULL,
                    had_problem BOOLEAN NOT NULL DEFAULT FALSE,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (monitored_country_id, battle_id)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS battle_orders_once (
                    monitored_country_id BIGINT NOT NULL
                        REFERENCES monitored_countries(id)
                        ON DELETE CASCADE,
                    battle_id BIGINT NOT NULL,
                    winner_side VARCHAR(10) NOT NULL
                        CHECK (winner_side IN ('DEFENDER', 'ATTACKER')),
                    created_by_telegram_id BIGINT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (monitored_country_id, battle_id)
                )
                """
            )
            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_monitor_alert_state_updated
                ON monitor_alert_state (updated_at)
                """
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS vacias_group_grants (
                    chat_id BIGINT NOT NULL,
                    telegram_user_id BIGINT NOT NULL,
                    PRIMARY KEY (chat_id, telegram_user_id)
                )
                """
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS vacias_user_quota (
                    telegram_user_id BIGINT PRIMARY KEY,
                    requested_at TIMESTAMPTZ[] NOT NULL DEFAULT '{}'
                )
                """
            )


def reservar_consulta_vacias(user_id):
    """Reserve a delegated lookup; return seconds to wait, or zero if admitted."""
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO vacias_user_quota (telegram_user_id)
                VALUES (%s) ON CONFLICT DO NOTHING
                """,
                (user_id,),
            )
            cur.execute(
                """
                SELECT requested_at FROM vacias_user_quota
                WHERE telegram_user_id = %s FOR UPDATE
                """,
                (user_id,),
            )
            solicitudes = cur.fetchone()[0]
            # Read the database clock after acquiring the row lock.
            cur.execute("SELECT clock_timestamp()")
            ahora = cur.fetchone()[0]
            vigentes = [fecha for fecha in solicitudes if fecha > ahora - VENTANA_VACIAS]
            if len(vigentes) >= LIMITE_VACIAS_POR_HORA:
                restante = min(vigentes) + VENTANA_VACIAS - ahora
                return restante.seconds + bool(restante.microseconds)
            cur.execute(
                """
                UPDATE vacias_user_quota SET requested_at = %s
                WHERE telegram_user_id = %s
                """,
                (vigentes + [ahora], user_id),
            )
            return 0


def tiene_permiso_vacias(chat_id, user_id):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT 1 FROM vacias_group_grants
                WHERE chat_id = %s AND telegram_user_id = %s
                """,
                (chat_id, user_id),
            )
            return cur.fetchone() is not None


def configurar_permiso_vacias(chat_id, user_id, permitir):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            if permitir:
                cur.execute(
                    """
                    INSERT INTO vacias_group_grants (chat_id, telegram_user_id)
                    VALUES (%s, %s) ON CONFLICT DO NOTHING
                    """,
                    (chat_id, user_id),
                )
            else:
                cur.execute(
                    """
                    DELETE FROM vacias_group_grants
                    WHERE chat_id = %s AND telegram_user_id = %s
                    """,
                    (chat_id, user_id),
                )


def aplicar_alta_inicial_de_paises():
    """Apply the approved country additions once, without changing later choices."""
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS monitor_data_migrations (
                    migration_key TEXT PRIMARY KEY
                )
                """
            )
            cur.execute(
                """
                INSERT INTO monitor_data_migrations (migration_key)
                VALUES (%s)
                ON CONFLICT (migration_key) DO NOTHING
                RETURNING migration_key
                """,
                ("20261203_enable_egypt_chile_brazil",),
            )
            if cur.fetchone() is None:
                return

            cur.execute(
                """
                INSERT INTO monitored_countries (
                    erepublik_country_id, name, telegram_command, active
                )
                VALUES (%s, %s, %s, TRUE), (%s, %s, %s, TRUE), (%s, %s, %s, TRUE)
                ON CONFLICT (erepublik_country_id) DO UPDATE
                SET name = EXCLUDED.name,
                    active = TRUE,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (165, "Egypt", "egypt", 64, "Chile", "chile", 9, "Brazil", "brazil"),
            )

    print("Country migration committed: Egypt, Chile, Brazil", flush=True)


def obtener_id_dueno():
    raw = os.getenv("BOT_OWNER_TELEGRAM_ID", "").strip()
    if not re.fullmatch(r"[1-9][0-9]{0,15}", raw) or int(raw) >= 2**52:
        return None
    return int(raw)


def es_admin(update: Update, monitor_id=None):
    # Telegram authenticates effective_user. Group administrator roles and
    # legacy country_admins rows never grant privileges in this installation.
    dueno = obtener_id_dueno()
    usuario = update.effective_user
    return dueno is not None and usuario is not None and usuario.id == dueno


def obtener_admin_chat_default(monitor_id):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT telegram_user_id
                FROM country_admins
                WHERE monitored_country_id = %s
                  AND active = TRUE
                ORDER BY id
                LIMIT 1
                """,
                (monitor_id,),
            )
            row = cur.fetchone()
    return int(row[0]) if row else None


def guardar_admin(monitor_id, telegram_user_id, telegram_username=None):
    """Activa o crea un administrador para el país indicado."""
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO country_admins (
                    monitored_country_id,
                    telegram_user_id,
                    telegram_username,
                    active
                )
                VALUES (%s, %s, %s, TRUE)
                ON CONFLICT (monitored_country_id, telegram_user_id)
                DO UPDATE SET
                    telegram_username = EXCLUDED.telegram_username,
                    active = TRUE
                """,
                (
                    int(monitor_id),
                    int(telegram_user_id),
                    telegram_username,
                ),
            )


def quitar_admin(monitor_id, telegram_user_id):
    """Desactiva un administrador sin dejar el país sin administradores."""
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*)
                FROM country_admins
                WHERE monitored_country_id = %s
                  AND active = TRUE
                """,
                (int(monitor_id),),
            )
            cantidad_admins = int(cur.fetchone()[0])

            if cantidad_admins <= 1:
                return False

            cur.execute(
                """
                UPDATE country_admins
                SET active = FALSE
                WHERE monitored_country_id = %s
                  AND telegram_user_id = %s
                  AND active = TRUE
                """,
                (int(monitor_id), int(telegram_user_id)),
            )
            return cur.rowcount > 0


def obtener_setting(monitor_id, key, default=None):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT setting_value
                FROM country_settings
                WHERE monitored_country_id = %s
                  AND setting_key = %s
                LIMIT 1
                """,
                (monitor_id, key),
            )
            row = cur.fetchone()
    return str(row[0]) if row else default


def guardar_setting(monitor_id, key, value):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO country_settings (
                    monitored_country_id,
                    setting_key,
                    setting_value,
                    updated_at
                )
                VALUES (%s, %s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (monitored_country_id, setting_key)
                DO UPDATE SET
                    setting_value = EXCLUDED.setting_value,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (monitor_id, key, str(value)),
            )


def obtener_prioridad_difusion(monitor_id):
    # Ignore legacy country-wide priorities: they cannot identify a past battle.
    valor = obtener_setting(monitor_id, "difusion_priority_battle")
    try:
        battle_id = int(valor)
    except (ValueError, TypeError):
        return None
    return battle_id if battle_id > 0 else None


def buscar_conflicto_destino(cur, monitor_id, chat_id):
    cur.execute(
        """
        SELECT m.name
        FROM monitored_countries m
        LEFT JOIN country_settings s
          ON s.monitored_country_id = m.id AND s.setting_key = 'alert_chat_id'
        LEFT JOIN country_settings a
          ON a.monitored_country_id = m.id AND a.setting_key = 'group_access'
        WHERE m.active = TRUE AND m.id <> %s AND (
            (
                s.setting_value = %s
                AND COALESCE(a.setting_value, CASE WHEN m.erepublik_country_id = 27
                                                   THEN 'allowed' ELSE 'blocked' END) = 'allowed'
            ) OR (
                m.erepublik_country_id = 27
                AND a.setting_value IS NULL
                AND NULLIF(s.setting_value, '') IS NULL
                AND %s::text = %s::text
            )
        )
        ORDER BY m.id LIMIT 1
        """,
        (monitor_id, str(chat_id), chat_id, obtener_id_dueno()),
    )
    row = cur.fetchone()
    return str(row[0]) if row else None


def configurar_destino_monitor(monitor_id, chat_id):
    """Save explicit routing and enable the monitor in one transaction."""
    chat_id = str(int(chat_id))
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(%s)", (27300964,))
            conflicto = buscar_conflicto_destino(cur, monitor_id, chat_id)
            if conflicto:
                return conflicto
            cur.execute(
                """
                INSERT INTO country_settings (monitored_country_id, setting_key, setting_value)
                VALUES (%s, 'alert_chat_id', %s), (%s, 'alerts_enabled', 'true'),
                       (%s, 'group_access', 'allowed')
                ON CONFLICT (monitored_country_id, setting_key) DO UPDATE
                SET setting_value = EXCLUDED.setting_value, updated_at = CURRENT_TIMESTAMP
                """,
                (monitor_id, chat_id, monitor_id, monitor_id),
            )
    return None


def revocar_destino_monitor(monitor_id):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(%s)", (27300964,))
            cur.execute(
                """
                INSERT INTO country_settings (monitored_country_id, setting_key, setting_value)
                VALUES (%s, 'alert_chat_id', ''), (%s, 'alerts_enabled', 'false'),
                       (%s, 'group_access', 'blocked')
                ON CONFLICT (monitored_country_id, setting_key) DO UPDATE
                SET setting_value = EXCLUDED.setting_value, updated_at = CURRENT_TIMESTAMP
                """,
                (monitor_id, monitor_id, monitor_id),
            )


def obtener_monitor_autorizado_chat(chat_id):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT m.id, m.erepublik_country_id, m.name, m.telegram_command
                FROM monitored_countries m
                JOIN country_settings s
                  ON s.monitored_country_id = m.id AND s.setting_key = 'alert_chat_id'
                LEFT JOIN country_settings a
                  ON a.monitored_country_id = m.id AND a.setting_key = 'group_access'
                WHERE m.active = TRUE AND s.setting_value = %s
                  AND COALESCE(a.setting_value, CASE WHEN m.erepublik_country_id = 27
                                                     THEN 'allowed' ELSE 'blocked' END) = 'allowed'
                ORDER BY (m.erepublik_country_id = 27) DESC, m.id
                LIMIT 1
                """,
                (str(chat_id),),
            )
            row = cur.fetchone()
    return fila_a_monitor(row) if row else None


def obtener_config_envio(monitor_id):
    config = obtener_config_monitor(monitor_id)
    chat_id = config["chat_id"]
    config["conflicto_destino"] = None
    # Preserve the legacy Argentina destination if old data contains a collision.
    if chat_id and config["enabled"] and config["monitor"]["erepublik_country_id"] != 27:
        with conectar_db() as conn:
            with conn.cursor() as cur:
                config["conflicto_destino"] = buscar_conflicto_destino(cur, monitor_id, chat_id)
    return config


def obtener_config_monitor(monitor_id=None):
    monitor = (
        obtener_monitor_por_id(monitor_id)
        if monitor_id is not None
        else resolver_monitor_contexto(None)
    )

    if monitor is None:
        raise ValueError("No se encontró el país monitoreado")

    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT setting_key, setting_value FROM country_settings
                WHERE monitored_country_id = %s AND setting_key IN (
                    'alerts_enabled', 'monitor_interval_seconds', 'alert_chat_id',
                    'last_monitor_check', 'last_monitor_error', 'group_access'
                )
                """,
                (monitor["id"],),
            )
            settings = dict(cur.fetchall())
    enabled = valor_bool(settings.get("alerts_enabled", "true"), default=True)

    try:
        interval = int(settings.get("monitor_interval_seconds", DEFAULT_MONITOR_INTERVAL_SECONDS))
    except (TypeError, ValueError):
        interval = DEFAULT_MONITOR_INTERVAL_SECONDS

    interval = max(
        MIN_MONITOR_INTERVAL_SECONDS,
        min(MAX_MONITOR_INTERVAL_SECONDS, interval),
    )

    chat_raw = settings.get("alert_chat_id")
    chat_id = None
    destino_heredado = False
    acceso = settings.get(
        "group_access", "allowed" if monitor["erepublik_country_id"] == 27 else "blocked"
    )
    if chat_raw and acceso == "allowed":
        try:
            chat_id = int(chat_raw) or None
        except (TypeError, ValueError):
            pass
    elif not chat_raw and "group_access" not in settings and monitor["erepublik_country_id"] == 27:
        # The only allowed legacy fallback is a direct message to the owner.
        chat_id = obtener_id_dueno()
        destino_heredado = chat_id is not None

    return {
        "monitor": monitor,
        "enabled": enabled,
        "interval": interval,
        "chat_id": chat_id,
        "destino_heredado": destino_heredado,
        "last_check": settings.get("last_monitor_check"),
        "last_error": settings.get("last_monitor_error"),
    }


def normalizar_intervalo_monitor(monitor_id):
    raw = obtener_setting(
        monitor_id,
        "monitor_interval_seconds",
        None,
    )

    if raw is None:
        guardar_setting(
            monitor_id,
            "monitor_interval_seconds",
            DEFAULT_MONITOR_INTERVAL_SECONDS,
        )
        return

    try:
        actual = int(raw)
    except (TypeError, ValueError):
        guardar_setting(
            monitor_id,
            "monitor_interval_seconds",
            DEFAULT_MONITOR_INTERVAL_SECONDS,
        )
        return

    if actual == LEGACY_DEFAULT_MONITOR_INTERVAL_SECONDS:
        guardar_setting(
            monitor_id,
            "monitor_interval_seconds",
            DEFAULT_MONITOR_INTERVAL_SECONDS,
        )


def obtener_reglas_campania(monitor_id=None):
    monitor = (
        obtener_monitor_por_id(monitor_id)
        if monitor_id is not None
        else resolver_monitor_contexto(None)
    )

    if monitor is None:
        raise ValueError("No se encontró el país monitoreado")

    reglas = {}

    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT opponent_country_id, winner_side
                FROM campaign_orders
                WHERE monitored_country_id = %s
                  AND active = TRUE
                """,
                (monitor["id"],),
            )
            for opponent_country_id, winner_side in cur.fetchall():
                regla_app = DB_TO_APP_RULE.get(str(winner_side).upper())
                if regla_app:
                    reglas[int(opponent_country_id)] = regla_app

    return reglas


def obtener_ordenes_unicas(monitor_id):
    ordenes = {}
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT battle_id, winner_side
                FROM battle_orders_once
                WHERE monitored_country_id = %s
                """,
                (int(monitor_id),),
            )
            for battle_id, winner_side in cur.fetchall():
                regla_app = DB_TO_APP_RULE.get(str(winner_side).upper())
                if regla_app:
                    ordenes[int(battle_id)] = regla_app
    return ordenes


def guardar_orden_unica(monitor_id, battle_id, regla_app, telegram_user_id):
    winner_side = APP_TO_DB_RULE[regla_app]
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO battle_orders_once (
                    monitored_country_id,
                    battle_id,
                    winner_side,
                    created_by_telegram_id,
                    updated_at
                )
                VALUES (%s, %s, %s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (monitored_country_id, battle_id)
                DO UPDATE SET
                    winner_side = EXCLUDED.winner_side,
                    created_by_telegram_id = EXCLUDED.created_by_telegram_id,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    int(monitor_id),
                    int(battle_id),
                    winner_side,
                    int(telegram_user_id),
                ),
            )


def eliminar_orden_unica(monitor_id, battle_id):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM battle_orders_once
                WHERE monitored_country_id = %s
                  AND battle_id = %s
                """,
                (int(monitor_id), int(battle_id)),
            )
            return cur.rowcount > 0


def limpiar_ordenes_unicas(monitor_id, battle_ids):
    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM battle_orders_once
                WHERE monitored_country_id = %s
                  AND NOT (battle_id = ANY(%s))
                """,
                (int(monitor_id), list(map(int, battle_ids))),
            )


def guardar_orden(monitor_id, opponent_country_id, regla_app, telegram_user_id):
    monitor = obtener_monitor_por_id(monitor_id)
    if monitor is None:
        raise ValueError("No se encontró el país monitoreado")

    winner_side = APP_TO_DB_RULE[regla_app]

    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO campaign_orders (
                    monitored_country_id,
                    opponent_country_id,
                    winner_side,
                    active,
                    created_by_telegram_id,
                    updated_at
                )
                VALUES (%s, %s, %s, TRUE, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (
                    monitored_country_id,
                    opponent_country_id
                )
                DO UPDATE SET
                    winner_side = EXCLUDED.winner_side,
                    active = TRUE,
                    created_by_telegram_id = EXCLUDED.created_by_telegram_id,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    monitor["id"],
                    int(opponent_country_id),
                    winner_side,
                    int(telegram_user_id),
                ),
            )


def desactivar_orden(monitor_id, opponent_country_id):
    monitor = obtener_monitor_por_id(monitor_id)
    if monitor is None:
        raise ValueError("No se encontró el país monitoreado")

    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE campaign_orders
                SET
                    active = FALSE,
                    updated_at = CURRENT_TIMESTAMP
                WHERE monitored_country_id = %s
                  AND opponent_country_id = %s
                  AND active = TRUE
                """,
                (monitor["id"], int(opponent_country_id)),
            )
            return cur.rowcount > 0


# ============================================================
# EREPUBLIK
# ============================================================

def obtener_cookie():
    cookie = os.getenv("EREPUBLIK_COOKIE")
    if not cookie:
        raise ValueError("No se encontró EREPUBLIK_COOKIE")
    return cookie.strip()


def headers_ajax():
    return {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/151.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": f"{EREPUBLIK_BASE_URL}/en/military/campaigns",
        "Cookie": obtener_cookie(),
    }


def consultar_campanas():
    response = requests.get(
        f"{EREPUBLIK_BASE_URL}/en/military/campaignsJson/list",
        headers=headers_ajax(),
        timeout=20,
    )

    if response.status_code != 200:
        raise ValueError(
            f"campaignsJson/list respondió HTTP {response.status_code}"
        )

    try:
        return response.json()
    except ValueError as exc:
        raise ValueError(
            "campaignsJson/list no devolvió JSON"
        ) from exc


def obtener_batallas(data):
    resultado = {}

    def recorrer(valor):
        if isinstance(valor, dict):
            for clave, contenido in valor.items():
                if (
                    isinstance(contenido, dict)
                    and str(clave).isdigit()
                    and isinstance(contenido.get("inv"), dict)
                    and isinstance(contenido.get("def"), dict)
                ):
                    try:
                        resultado[int(clave)] = contenido
                    except ValueError:
                        pass
                recorrer(contenido)

        elif isinstance(valor, list):
            for item in valor:
                recorrer(item)

    recorrer(data)
    return resultado


def buscar_batalla(data, battle_id):
    return obtener_batallas(data).get(int(battle_id))


def obtener_divisiones(batalla):
    resultado = {}
    divisiones = batalla.get("div", {})

    if not isinstance(divisiones, dict):
        return resultado

    for zone_id, division_data in divisiones.items():
        if not isinstance(division_data, dict):
            continue

        try:
            division_id = int(division_data.get("div"))
        except (TypeError, ValueError):
            continue

        if division_id not in DIVISIONES:
            continue

        wall = division_data.get("wall", {})
        if not isinstance(wall, dict):
            continue

        country_id = wall.get("for")
        porcentaje = wall.get("dom")

        if country_id is None or porcentaje is None:
            continue

        try:
            resultado[division_id] = {
                "zone_id": int(zone_id),
                "country_id": int(country_id),
                "percentage": float(porcentaje),
            }
        except (TypeError, ValueError):
            continue

    return resultado


def resolver_division(texto):
    if texto is None:
        return None
    return DIVISIONES_ALIAS.get(str(texto).strip().lower())


def obtener_inicio_batalla(batalla):
    valor = batalla.get("start")
    if valor is None:
        return None

    try:
        if isinstance(valor, (int, float)) or str(valor).isdigit():
            return datetime.fromtimestamp(float(valor), tz=timezone.utc)
        return parsear_timestamp_utc(valor)
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def obtener_hora_servidor(data, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    servidor = data.get("time") if isinstance(data, dict) else None
    if servidor is None:
        return ahora

    try:
        return datetime.fromtimestamp(float(servidor), tz=timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return ahora


def obtener_minuto_batalla(item, ahora=None):
    inicio = obtener_inicio_batalla(item["batalla"])
    if inicio is None:
        return None

    hora_actual = item.get("server_time")
    if hora_actual is None:
        hora_actual = ahora or datetime.now(timezone.utc)
    else:
        hora_actual = obtener_hora_servidor({"time": hora_actual}, ahora)

    return max(0, int((hora_actual - inicio).total_seconds() // 60))


def formatear_antiguedad(segundos):
    minutos = max(0, int(segundos // 60))
    horas, minutos = divmod(minutos, 60)
    if horas:
        return f"{horas} h {minutos} min"
    return f"{minutos} min"


def division_tiene_lado_sin_dominio(datos_division):
    porcentaje = float(datos_division["percentage"])
    return (
        abs(porcentaje - 50) <= 0.001
        or abs(porcentaje) <= 0.001
        or abs(porcentaje - 100) <= 0.001
    )


def formatear_lado_sin_dominio(datos_division, invader_id, defender_id):
    porcentaje = float(datos_division["percentage"])
    if abs(porcentaje - 50) <= 0.001:
        return "ambos lados"

    if porcentaje <= 0.001:
        lado = datos_division["country_id"]
    else:
        lado = (
            defender_id
            if datos_division["country_id"] == invader_id
            else invader_id
        )
    return nombre_pais(lado)


def obtener_batallas_vacias(data, division_id, minutos, ahora=None):
    """Busca rondas sin dominio en una división y con antigüedad mínima."""
    ahora = obtener_hora_servidor(data, ahora)

    resultado = []
    antiguedad_minima = float(minutos) * 60

    for battle_id, batalla in obtener_batallas(data).items():
        inv = batalla.get("inv", {})
        defender = batalla.get("def", {})
        try:
            invader_id = int(inv.get("id"))
            defender_id = int(defender.get("id"))
        except (TypeError, ValueError):
            continue

        item = {
            "battle_id": battle_id,
            "batalla": batalla,
            "country_id": invader_id,
            "rival_id": defender_id,
            "rol": "atacante",
            "invader_id": invader_id,
            "defender_id": defender_id,
        }
        inicio = obtener_inicio_batalla(item["batalla"])
        if inicio is None:
            continue

        antiguedad = (ahora - inicio).total_seconds()
        if antiguedad <= antiguedad_minima:
            continue

        datos_division = obtener_divisiones(item["batalla"]).get(division_id)
        if datos_division is None:
            continue

        # La pared permite detectar los casos útiles para buscar medalla:
        # empate total o un lado completamente en cero.
        if not division_tiene_lado_sin_dominio(datos_division):
            continue

        resultado.append({
            **item,
            "division_id": division_id,
            "division": datos_division,
            "antiguedad_segundos": antiguedad,
        })

    resultado.sort(key=lambda x: x["antiguedad_segundos"], reverse=True)
    return resultado


def porcentaje_pais(datos_division, country_id):
    if datos_division["country_id"] == country_id:
        return datos_division["percentage"]
    return 100 - datos_division["percentage"]


def buscar_batallas_pais(data, country_id):
    resultado = []

    for battle_id, batalla in obtener_batallas(data).items():
        inv = batalla.get("inv", {})
        defender = batalla.get("def", {})

        try:
            invader_id = int(inv.get("id"))
            defender_id = int(defender.get("id"))
        except (TypeError, ValueError):
            continue

        if country_id not in {invader_id, defender_id}:
            continue

        if invader_id == country_id:
            rival_id = defender_id
            rol = "atacante"
        else:
            rival_id = invader_id
            rol = "defensor"

        resultado.append({
            "battle_id": battle_id,
            "batalla": batalla,
            "country_id": country_id,
            "rival_id": rival_id,
            "rol": rol,
            "invader_id": invader_id,
            "defender_id": defender_id,
            "server_time": data.get("time") if isinstance(data, dict) else None,
        })

    resultado.sort(key=lambda x: x["battle_id"], reverse=True)
    return resultado


def obtener_score_pais(item):
    batalla = item["batalla"]
    inv = batalla.get("inv", {})
    defender = batalla.get("def", {})

    puntos_invader = inv.get("points", 0)
    puntos_defender = defender.get("points", 0)

    if item["invader_id"] == item["country_id"]:
        return puntos_invader, puntos_defender

    return puntos_defender, puntos_invader


# ============================================================
# OBJETIVOS / INDICADORES
# ============================================================

def obtener_objetivo_auto(item, reglas_campania, ordenes_unicas=None):
    ordenes_unicas = ordenes_unicas or {}
    regla = ordenes_unicas.get(item["battle_id"])
    if regla is None:
        regla = reglas_campania.get(item["rival_id"])
    if regla is None:
        return None

    pais_es_atacante = item["invader_id"] == item["country_id"]
    pais_es_defensor = item["defender_id"] == item["country_id"]

    if regla == "DEFENSOR":
        return "GANAR" if pais_es_defensor else "PERDER"

    if regla == "ATACANTE":
        return "GANAR" if pais_es_atacante else "PERDER"

    return None


def pais_ganaria_division(
    porcentaje_pais_actual,
    porcentaje_rival,
    pais_es_defensor,
):
    if porcentaje_pais_actual > porcentaje_rival:
        return True
    if porcentaje_pais_actual < porcentaje_rival:
        return False
    return pais_es_defensor


def indicador_division(
    porcentaje_pais_actual,
    porcentaje_rival,
    objetivo,
    pais_es_defensor,
):
    if objetivo is None:
        return ""

    pais_ganaria = pais_ganaria_division(
        porcentaje_pais_actual,
        porcentaje_rival,
        pais_es_defensor,
    )

    if objetivo == "GANAR":
        return "" if pais_ganaria else DIVISION_ERROR_MARKER

    if objetivo == "PERDER":
        return DIVISION_ERROR_MARKER if pais_ganaria else ""

    return ""


def indicador_score(puntos_pais, puntos_rival, objetivo):
    if objetivo is None:
        return ""

    puntos_pais = float(puntos_pais)
    puntos_rival = float(puntos_rival)

    if puntos_pais == puntos_rival:
        return ""

    pais_gana = puntos_pais > puntos_rival

    if objetivo == "GANAR":
        return "" if pais_gana else GENERAL_SCORE_ERROR_MARKER

    if objetivo == "PERDER":
        return GENERAL_SCORE_ERROR_MARKER if pais_gana else ""

    return ""


def alerta_score_general_alcanzada(
    puntos_pais,
    puntos_rival,
    objetivo,
    umbral=GENERAL_SCORE_ALERT_THRESHOLDS[0],
):
    """Indica si el lado que contradice la orden alcanzó el umbral."""
    puntos_pais = float(puntos_pais)
    puntos_rival = float(puntos_rival)
    umbral = float(umbral)

    umbral_alcanzado = obtener_umbral_score_general(
        puntos_pais,
        puntos_rival,
        objetivo,
        (umbral,),
    )
    return umbral_alcanzado is not None


def obtener_umbral_score_general(
    puntos_pais,
    puntos_rival,
    objetivo,
    umbrales=GENERAL_SCORE_ALERT_THRESHOLDS,
):
    """Devuelve el mayor escalón alcanzado por el lado equivocado."""
    puntos_pais = float(puntos_pais)
    puntos_rival = float(puntos_rival)

    if objetivo == "GANAR" and puntos_pais < puntos_rival:
        puntaje_equivocado = puntos_rival
    elif objetivo == "PERDER" and puntos_pais > puntos_rival:
        puntaje_equivocado = puntos_pais
    else:
        return None

    alcanzados = [
        int(umbral)
        for umbral in umbrales
        if puntaje_equivocado >= float(umbral)
    ]
    return max(alcanzados) if alcanzados else None


# ============================================================
# FORMATO DE BATALLAS
# ============================================================

def datos_visuales_batalla(item, reglas_campania, ordenes_unicas=None):
    objetivo = obtener_objetivo_auto(
        item,
        reglas_campania,
        ordenes_unicas,
    )
    pais_es_defensor = item["defender_id"] == item["country_id"]
    puntos_pais, puntos_rival = obtener_score_pais(item)
    divisiones = obtener_divisiones(item["batalla"])

    detalle_divisiones = {}
    for division_id in (3, 4, 11):
        datos = divisiones.get(division_id)
        if datos is None:
            continue

        pct_pais = porcentaje_pais(datos, item["country_id"])
        pct_rival = 100 - pct_pais

        detalle_divisiones[division_id] = {
            "pais": pct_pais,
            "rival": pct_rival,
            "indicador": indicador_division(
                pct_pais,
                pct_rival,
                objetivo,
                pais_es_defensor,
            ),
        }

    return {
        "objetivo": objetivo,
        "puntos_pais": puntos_pais,
        "puntos_rival": puntos_rival,
        "indicador_score": indicador_score(
            puntos_pais,
            puntos_rival,
            objetivo,
        ),
        "divisiones": detalle_divisiones,
    }


def formatear_batalla_pais(item, reglas_campania, ordenes_unicas=None):
    battle_id = item["battle_id"]
    rival = html.escape(nombre_pais(item["rival_id"]))
    icono_rol = "⚔️" if item["rol"] == "atacante" else "🛡️"

    url = f"{EREPUBLIK_BASE_URL}/en/military/battlefield/{battle_id}"
    rival_link = f'<a href="{url}">{rival}</a>'
    minuto = obtener_minuto_batalla(item)
    etiqueta_minuto = f" | ⏱️ Minuto {minuto}" if minuto is not None else ""

    visual = datos_visuales_batalla(
        item,
        reglas_campania,
        ordenes_unicas,
    )
    objetivo = visual["objetivo"]

    es_unica = item["battle_id"] in (ordenes_unicas or {})
    etiqueta = "[ÚNICA]" if es_unica else "[AUTO]"
    etiqueta_objetivo = (
        f" | <b>{etiqueta} {objetivo}</b>"
        if objetivo
        else ""
    )

    score_pais = formatear_score(visual["puntos_pais"])
    score_rival = formatear_score(visual["puntos_rival"])
    color_score = visual["indicador_score"]

    texto_score = f"T {score_pais}-{score_rival}"
    if color_score:
        texto_score = f"{color_score} {texto_score}"

    partes = []
    for division_id in (3, 4, 11):
        nombre = DIVISIONES[division_id]
        detalle = visual["divisiones"].get(division_id)

        if detalle is None:
            partes.append(f"{nombre} --")
            continue

        texto = (
            f"{nombre} "
            f"{formatear_porcentaje(detalle['pais'])}%-"
            f"{formatear_porcentaje(detalle['rival'])}%"
        )

        if detalle["indicador"]:
            texto = f"{detalle['indicador']} {texto}"

        partes.append(texto)

    return (
        f"{icono_rol} {rival_link}{etiqueta_objetivo}"
        f"{etiqueta_minuto}\n"
        f"{texto_score} | {' | '.join(partes)}"
    )


def formatear_ordenes_difusion(
    batallas,
    reglas_campania,
    ordenes_unicas=None,
    limite=MAX_TEXTO_DIFUSION,
    *,
    batalla_prioritaria=None,
):
    """Genera el texto corto para difundir por WhatsApp o eRepublik."""
    encabezado = "ORDENES"

    ordenadas = []
    for item in batallas:
        visual = datos_visuales_batalla(
            item,
            reglas_campania,
            ordenes_unicas,
        )
        if not visual["objetivo"]:
            continue

        prioridad = {"PERDER": 0, "GANAR": 1}.get(
            visual["objetivo"],
            2,
        )
        es_prio = batalla_prioritaria is not None and item["battle_id"] == batalla_prioritaria
        ordenadas.append((-1 if es_prio else prioridad, item, visual))

    lineas = []
    compactas = []
    for prioridad, item, visual in sorted(ordenadas, key=lambda valor: valor[0]):
        orden = "SE GANA" if visual["objetivo"] == "GANAR" else "SE PIERDE"
        pais = f"{bandera_pais(item['rival_id'])} {nombre_pais(item['rival_id'])}"
        if prioridad == -1:
            # Reorder the actual order, without adding an extra copy.
            lineas.append(f"⚠️ PRIO: {pais.upper()} - {orden} ⚠️")
            compactas.append(f"⚠️ PRIO: {pais.upper()}: {orden} ⚠️")
        else:
            lineas.append(f"{pais} — {orden}")
            compactas.append(f"{pais}: {orden}")

    if not lineas:
        return (encabezado + "\nNo hay órdenes activas.")[:limite]

    def unir_lineas(filas, incluir_encabezado=False):
        partes = [encabezado] if incluir_encabezado else []
        for fila in filas:
            if partes:
                anterior_es_prio = partes[-1].startswith("⚠️ PRIO:")
                actual_es_prio = fila.startswith("⚠️ PRIO:")
                if anterior_es_prio != actual_es_prio:
                    partes.append("")
            partes.append(fila)
        return "\n".join(partes)

    objetivo = min(OBJETIVO_TEXTO_DIFUSION, limite)
    resultado = unir_lineas(lineas, incluir_encabezado=True)
    if len(resultado) <= objetivo:
        return resultado

    # Los 280 caracteres son un objetivo, no una razón para omitir órdenes.
    resultado = unir_lineas(compactas, incluir_encabezado=True)
    if lineas[0].startswith("⚠️ PRIO:") and len(resultado) <= objetivo:
        return resultado
    resultado = unir_lineas(compactas)
    if len(resultado) <= limite:
        return resultado

    for cantidad in range(len(compactas) - 1, -1, -1):
        restantes = len(compactas) - cantidad
        aviso = f"... (+{restantes} ordenes)"
        resultado = unir_lineas([*compactas[:cantidad], aviso])
        if len(resultado) <= limite:
            return resultado

    return encabezado[:limite]


# ============================================================
# MONITOR AUTOMÁTICO
# ============================================================

def evaluar_batalla_para_alerta(item, reglas_campania, ordenes_unicas=None):
    visual = datos_visuales_batalla(
        item,
        reglas_campania,
        ordenes_unicas,
    )
    objetivo = visual["objetivo"]

    if objetivo is None:
        return None

    problemas = []
    umbral_score = None

    if visual["indicador_score"] == GENERAL_SCORE_ERROR_MARKER:
        problemas.append("T")
        umbral_score = obtener_umbral_score_general(
            visual["puntos_pais"],
            visual["puntos_rival"],
            objetivo,
        )
        if umbral_score is not None:
            problemas.append(f"T≥{umbral_score}")

    partes = [
        f"T {formatear_score(visual['puntos_pais'])}-"
        f"{formatear_score(visual['puntos_rival'])}"
    ]

    for division_id in (3, 4, 11):
        detalle = visual["divisiones"].get(division_id)
        if detalle:
            partes.append(
                f"{DIVISIONES[division_id]} "
                f"{formatear_porcentaje(detalle['pais'])}%-"
                f"{formatear_porcentaje(detalle['rival'])}%"
            )

    return {
        "battle_id": item["battle_id"],
        "rival_id": item["rival_id"],
        "objetivo": objetivo,
        "problemas": problemas,
        "signature": ",".join(problemas) if problemas else "OK",
        "criticidad": "critica" if umbral_score in {100, 130} else "normal",
        "umbral_score": umbral_score,
        "nivel_alerta": (
            "PRIMERA ALERTA"
            if umbral_score == 50
            else "ALERTA CRÍTICA"
            if umbral_score in {100, 130}
            else None
        ),
        "resumen": " | ".join(partes),
    }


def procesar_estados_alerta(monitor_id, evaluaciones):
    eventos = []

    with conectar_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT battle_id, status_signature, had_problem
                FROM monitor_alert_state
                WHERE monitored_country_id = %s
                """,
                (monitor_id,),
            )

            previos = {
                int(battle_id): {
                    "signature": str(signature),
                    "had_problem": bool(had_problem),
                }
                for battle_id, signature, had_problem in cur.fetchall()
            }

            for ev in evaluaciones:
                battle_id = int(ev["battle_id"])
                previo = previos.get(battle_id)

                debe_notificar = False
                tipo = None

                umbral_anterior = max(
                    (
                        int(valor)
                        for valor in re.findall(r"T≥(\d+)", previo["signature"])
                    ),
                    default=0,
                ) if previo else 0
                umbral_actual = int(ev.get("umbral_score") or 0)

                if umbral_actual > umbral_anterior:
                    debe_notificar = True
                    tipo = (
                        "critica"
                        if ev.get("criticidad") == "critica"
                        else "alerta"
                    )

                actual_problem = bool(ev["problemas"])

                if debe_notificar:
                    eventos.append({
                        **ev,
                        "tipo": tipo,
                    })

                cur.execute(
                    """
                    INSERT INTO monitor_alert_state (
                        monitored_country_id,
                        battle_id,
                        status_signature,
                        had_problem,
                        updated_at
                    )
                    VALUES (%s, %s, %s, %s, CURRENT_TIMESTAMP)
                    ON CONFLICT (monitored_country_id, battle_id)
                    DO UPDATE SET
                        status_signature = EXCLUDED.status_signature,
                        had_problem = EXCLUDED.had_problem,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    (
                        monitor_id,
                        battle_id,
                        ev["signature"],
                        actual_problem,
                    ),
                )

            cur.execute(
                """
                DELETE FROM monitor_alert_state
                WHERE monitored_country_id = %s
                  AND updated_at < CURRENT_TIMESTAMP - INTERVAL '7 days'
                """,
                (monitor_id,),
            )

    return eventos


def formatear_reporte_monitor(
    monitor,
    batallas,
    reglas_campania,
    ordenes_unicas=None,
):
    """Construye el reporte periódico, incluso cuando no hay alertas."""
    def prioridad(item):
        objetivo = datos_visuales_batalla(
            item,
            reglas_campania,
            ordenes_unicas,
        )["objetivo"]
        return {"PERDER": 0, "GANAR": 1}.get(objetivo, 2)

    batallas_ordenadas = sorted(batallas, key=prioridad)
    encabezado = [
        f"📡 <b>CHEQUEO AUTOMÁTICO — {html.escape(monitor['name'])}</b>",
        f"Batallas activas: {len(batallas)}",
    ]

    if not batallas:
        encabezado.append("No hay batallas activas.")
        return "\n".join(encabezado)

    return "\n\n".join(
        encabezado
        + [
            formatear_batalla_pais(
                item,
                reglas_campania,
                ordenes_unicas,
            )
            for item in batallas_ordenadas
        ]
    )


def evaluar_monitor_sync(monitor_id=None):
    config = obtener_config_monitor(monitor_id)
    monitor = config["monitor"]

    if not config["enabled"]:
        return {
            "config": config,
            "events": [],
            "checked": False,
        }

    reglas = obtener_reglas_campania(monitor["id"])
    ordenes_unicas = obtener_ordenes_unicas(monitor["id"])

    data = consultar_campanas()
    batallas = buscar_batallas_pais(
        data,
        monitor["erepublik_country_id"],
    )
    limpiar_ordenes_unicas(
        monitor["id"],
        [item["battle_id"] for item in batallas],
    )
    ordenes_unicas = obtener_ordenes_unicas(monitor["id"])
    batallas_con_orden = [
        item
        for item in batallas
        if (
            item["rival_id"] in reglas
            or item["battle_id"] in ordenes_unicas
        )
    ]

    evaluaciones = []
    for item in batallas_con_orden:
        evaluacion = evaluar_batalla_para_alerta(
            item,
            reglas,
            ordenes_unicas,
        )
        if evaluacion:
            evaluaciones.append(evaluacion)

    eventos = procesar_estados_alerta(
        monitor["id"],
        evaluaciones,
    )

    guardar_setting(
        monitor["id"],
        "last_monitor_check",
        datetime.now(timezone.utc).isoformat(),
    )
    guardar_setting(
        monitor["id"],
        "last_monitor_error",
        "",
    )

    return {
        "config": config,
        "events": eventos,
        "battles": batallas,
        "rules": reglas,
        "one_time_orders": ordenes_unicas,
        "checked": True,
        "relevant_battles": len(evaluaciones),
    }


def formatear_evento_alerta(evento):
    rival = html.escape(nombre_pais(evento["rival_id"]))
    url = (
        f"{EREPUBLIK_BASE_URL}/en/military/battlefield/"
        f"{evento['battle_id']}"
    )

    if evento["tipo"] == "recuperado":
        titulo = f"✅ <b>RECUPERADO — {rival}</b>"
        estado = "Todo vuelve a estar alineado con la orden."
    elif evento["tipo"] == "critica":
        titulo = (
            f"⚠️ <b>{evento.get('nivel_alerta', 'ALERTA CRÍTICA')}"
            f" — {rival}</b>"
        )
        estado = (
            f"El lado incorrecto alcanzó "
            f"{evento.get('umbral_score')} puntos."
        )
    elif evento.get("nivel_alerta") == "PRIMERA ALERTA":
        titulo = f"🚨 <b>PRIMERA ALERTA — {rival}</b>"
        estado = (
            f"El lado incorrecto alcanzó "
            f"{evento.get('umbral_score')} puntos."
        )
    else:
        titulo = f"🚨 <b>ALERTA — {rival}</b>"
        estado = (
            "Fuera de objetivo: "
            + ", ".join(evento["problemas"])
        )

    return (
        f"{titulo}\n"
        f"Objetivo: <b>{evento['objetivo']}</b>\n"
        f"{estado}\n"
        f"{html.escape(evento['resumen'])}\n"
        f'<a href="{url}">Abrir batalla</a>'
    )


def formatear_evento_alerta_resumen(evento):
    rival = html.escape(nombre_pais(evento["rival_id"]))
    url = (
        f"{EREPUBLIK_BASE_URL}/en/military/battlefield/"
        f"{evento['battle_id']}"
    )
    tipo = (
        "⚠️"
        if evento["tipo"] == "critica"
        else "🚨"
        if evento["tipo"] == "alerta"
        else "✅"
    )
    problemas = ", ".join(evento["problemas"]) if evento["problemas"] else "OK"

    return (
        f"• {tipo} <a href=\"{url}\">{rival}</a> "
        f"({html.escape(evento['objetivo'])}) - "
        f"{html.escape(problemas)}"
    )


def dividir_texto_por_limite(texto, limite=3600):
    if len(texto) <= limite:
        return [texto]

    bloques = []
    actual = []
    longitud_actual = 0

    for linea in texto.splitlines():
        incremento = len(linea) + (1 if actual else 0)
        if actual and longitud_actual + incremento > limite:
            bloques.append("\n".join(actual))
            actual = [linea]
            longitud_actual = len(linea)
        else:
            actual.append(linea)
            longitud_actual += incremento

    if actual:
        bloques.append("\n".join(actual))

    return bloques


def formatear_bloques_eventos(monitor, eventos):
    if not eventos:
        return []

    bloques = []
    for tipo, titulo in (
        ("critica", "⚠️ ALERTAS CRÍTICAS"),
        ("alerta", "🚨 ALERTAS"),
        ("recuperado", "✅ RECUPERACIONES"),
    ):
        filtrados = [evento for evento in eventos if evento["tipo"] == tipo]
        if not filtrados:
            continue

        lineas = [
            f"{titulo} - {html.escape(monitor['name'])}",
            "",
        ]
        lineas.extend(
            formatear_evento_alerta_resumen(evento)
            for evento in filtrados
        )

        bloques.extend(dividir_texto_por_limite("\n".join(lineas)))

    return bloques


def parsear_timestamp_utc(valor):
    if not valor:
        return None

    try:
        fecha = datetime.fromisoformat(str(valor))
    except ValueError:
        return None

    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=timezone.utc)

    return fecha.astimezone(timezone.utc)


def monitor_debe_evaluarse(config, ahora=None):
    if not config["enabled"]:
        return False

    ultimo_chequeo = parsear_timestamp_utc(config["last_check"])
    if ultimo_chequeo is None:
        return True

    ahora = ahora or datetime.now(timezone.utc)
    transcurrido = (ahora - ultimo_chequeo).total_seconds()
    return transcurrido >= config["interval"]


async def guardar_estado_monitor(monitor_id, key, value):
    try:
        await asyncio.to_thread(guardar_setting, monitor_id, key, value)
    except Exception as error:
        print("Error guardando estado del monitor:", monitor_id, key, type(error).__name__, flush=True)


async def enviar_reportes_monitor(application, config, resultado):
    monitor = config["monitor"]
    monitor_id = monitor["id"]
    chat_id = config["chat_id"]
    if not chat_id:
        print("Monitor revisado sin destino:", monitor["name"], flush=True)
        return

    if config["conflicto_destino"]:
        await guardar_estado_monitor(
            monitor_id, "last_delivery_error",
            f"{chat_id} Destino compartido con {config['conflicto_destino']}; configurá otro chat.",
        )
        print("Monitor revisado con destino compartido:", monitor["name"], flush=True)
        return

    errores_envio = []
    try:
        reporte = formatear_reporte_monitor(
            monitor, resultado["battles"], resultado["rules"], resultado["one_time_orders"]
        )
        for parte in dividir_texto_por_limite(reporte):
            await application.bot.send_message(
                chat_id=chat_id, text=parte, parse_mode="HTML", disable_web_page_preview=True
            )
        print("Reporte automático entregado:", monitor["name"], flush=True)
        await guardar_estado_monitor(
            monitor_id, "last_report_sent",
            f"{chat_id} {datetime.now(timezone.utc).isoformat()}",
        )
    except Exception as error:
        print("Error enviando reporte:", monitor["name"], type(error).__name__, flush=True)
        errores_envio.append(f"Reporte: {type(error).__name__}")

    for bloque in formatear_bloques_eventos(monitor, resultado["events"]):
        try:
            await application.bot.send_message(
                chat_id=chat_id, text=bloque, parse_mode="HTML", disable_web_page_preview=True
            )
        except Exception as error:
            mensaje = f"Alerta especial: {type(error).__name__}"
            if mensaje not in errores_envio:
                errores_envio.append(mensaje)
            print("Error enviando alerta:", monitor["name"], type(error).__name__, flush=True)
    error_envio = f"{chat_id} " + "; ".join(errores_envio) if errores_envio else ""
    await guardar_estado_monitor(monitor_id, "last_delivery_error", error_envio)


async def monitor_pais_loop(application: Application, monitor):
    """Run one country's checks and deliveries independently of all others."""
    monitor_id = monitor["id"]
    try:
        await asyncio.to_thread(normalizar_intervalo_monitor, monitor_id)
    except Exception as error:
        print("Error inicializando monitor:", monitor["name"], type(error).__name__, flush=True)
        await guardar_estado_monitor(monitor_id, "last_monitor_error", f"Inicio: {type(error).__name__}")
    while True:
        espera = MONITOR_CONFIG_REFRESH_SECONDS
        fase = "Configuración"
        try:
            config = await asyncio.to_thread(obtener_config_monitor, monitor_id)
            ahora = datetime.now(timezone.utc)
            if monitor_debe_evaluarse(config, ahora):
                fase = "Revisión"
                resultado = await asyncio.to_thread(evaluar_monitor_sync, monitor_id)
                if resultado["checked"]:
                    fase = "Destino"
                    config_envio = await asyncio.to_thread(obtener_config_envio, monitor_id)
                    if config_envio["enabled"] and config_envio["chat_id"] == resultado["config"]["chat_id"]:
                        await enviar_reportes_monitor(application, config_envio, resultado)
            elif config["enabled"]:
                ultimo = parsear_timestamp_utc(config["last_check"])
                restante = config["interval"] - (ahora - ultimo).total_seconds()
                espera = min(espera, max(1, restante))
        except Exception as error:
            print("Error del monitor:", monitor["name"], fase, type(error).__name__, flush=True)
            if fase == "Destino" and resultado["config"]["chat_id"]:
                chat_id = resultado["config"]["chat_id"]
                await guardar_estado_monitor(
                    monitor_id, "last_delivery_error", f"{chat_id} Destino: {type(error).__name__}"
                )
            else:
                await guardar_estado_monitor(
                    monitor_id, "last_monitor_error", f"{fase}: {type(error).__name__}"
                )
        await asyncio.sleep(espera)


async def monitor_loop(application: Application):
    tareas = {}
    try:
        while True:
            try:
                activos = {
                    monitor["id"]: monitor
                    for monitor in await asyncio.to_thread(obtener_monitores_activos)
                }
            except Exception as error:
                # Existing workers keep running if discovery temporarily fails.
                print("Error leyendo países del monitor:", type(error).__name__, flush=True)
            else:
                for monitor_id, tarea in list(tareas.items()):
                    if monitor_id not in activos or tarea.done():
                        tarea.cancel()
                        await asyncio.gather(tarea, return_exceptions=True)
                        del tareas[monitor_id]
                for monitor_id, monitor in activos.items():
                    if monitor_id not in tareas:
                        tareas[monitor_id] = asyncio.create_task(monitor_pais_loop(application, monitor))
                        print("Monitor independiente iniciado:", monitor["name"], flush=True)
            await asyncio.sleep(MONITOR_CONFIG_REFRESH_SECONDS)
    finally:
        for tarea in tareas.values():
            tarea.cancel()
        await asyncio.gather(*tareas.values(), return_exceptions=True)


async def post_init(application: Application):
    await asyncio.to_thread(asegurar_esquema_monitor)
    application.bot_data["monitor_task"] = asyncio.create_task(monitor_loop(application))


async def post_shutdown(application: Application):
    task = application.bot_data.pop("monitor_task", None)
    if task:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


# ============================================================
# COMANDOS
# ============================================================

AYUDA_DUENO = (
    "🌎 <b>AYUDA — eRepublik Battle Tracker</b>\n\n"
    "/ayuda o /help — Muestra este listado de comandos.\n\n"
    "El bot muestra batallas activas y aplica las órdenes guardadas "
    "por los administradores. Las órdenes aparecen como [AUTO] y "
    "se conservan entre reinicios.\n\n"
    "<b>Comandos para usuarios</b>\n"
    "/paises — Lista los países disponibles.\n"
    "/pais — Muestra el país seleccionado.\n"
    "/pais &lt;país&gt; — Cambia el país del chat.\n"
    "/pais reset — Vuelve al país predeterminado.\n"
    "/ordenes — Muestra las órdenes activas.\n"
    "/difundir — Genera un texto compacto para WhatsApp o el juego, con banderas y órdenes.\n"
    "\n<b>Configurar órdenes (solo el dueño)</b>\n"
    "/orden &lt;país o ID&gt; defensor|atacante — Guarda una orden permanente para ese rival.\n"
    "Ejemplo: <code>/orden Chile defensor</code>\n"
    "/sinorden &lt;país o ID&gt; — Elimina la orden permanente de ese rival.\n"
    "/prio Chile — Prioriza solo la batalla activa actual contra Chile en /difundir. Si hay varias: /prio Chile <ID>.\n"
    "/prio — Consulta la batalla prioritaria; /sinprio — La quita sin cambiar las órdenes.\n"
    "<code>defensor</code>/<code>def</code> y <code>atacante</code>/<code>ataque</code> son opciones válidas.\n"
    "/ordenunica &lt;ID de batalla&gt; defensor|atacante — Cambia la orden solo para una batalla activa.\n"
    "Ejemplo: <code>/ordenunica 123456 atacante</code>\n"
    "/sinordenunica &lt;ID de batalla&gt; — Quita la excepción de esa batalla.\n"
    "La orden única no modifica la orden permanente y se elimina cuando termina esa batalla.\n"
    "/batallas — Muestra las batallas y los objetivos [AUTO].\n"
    "/vacias D3 50 — Busca rondas D3 con un lado en 0% y más de 50 minutos.\n"
    "/permitirvacias — Respondé a un mensaje de una persona para habilitarle solo /vacias en ese grupo.\n"
    "/revocarvacias — Respondé a un mensaje de esa persona para retirar el permiso del grupo.\n"
    "Si el bot no identifica a la persona citada, usá /permitirvacias &lt;User ID&gt; "
    "o /revocarvacias &lt;User ID&gt; en el grupo. La persona puede consultar su número con /id.\n"
    "/monitor — Muestra el estado de las alertas automáticas.\n"
    "/intervalo &lt;segundos&gt; — Ajusta el intervalo de este país (30 a 3600).\n"
    "/alertas on — Habilita este grupo para consultas y alertas.\n"
    "/alertas off — Pausa los reportes sin quitar el acceso a consultas.\n"
    "/alertas revocar — Quita el acceso y los reportes del grupo de este país.\n"
    "/chequear — Fuerza una revisión manual.\n"
    "/estado — Muestra el estado general del bot.\n"
    "/id — Muestra el ID de Telegram del usuario y del chat.\n"
    "/test — Prueba la conexión con eRepublik.\n\n"
    "<b>Cómo leer [AUTO]</b>\n"
    "[AUTO] GANAR o [AUTO] PERDER indica el objetivo calculado "
    "para el país seleccionado. 🔴 junto a T indica que el tanteador general "
    "está fuera del objetivo; ⚠️ junto a D3, D4 o A indica una "
    "división fuera de objetivo.\n\n"
    "El chequeo automático se envía siempre al chat de alertas "
    "según el intervalo configurado.\n\n"
    "Las alertas especiales solo se envían para batallas con una "
    "orden activa cuando el tanteador general va en contra del "
    "objetivo: a los 50 puntos es PRIMERA ALERTA; a los 100 y "
    "130 puntos es ALERTA CRÍTICA. A los 150 puntos la batalla "
    "se considera ganada."
)


async def help_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    chat = update.effective_chat
    dueno = es_admin(update)
    if dueno and chat and chat.type == "private":
        await update.message.reply_text(AYUDA_DUENO, parse_mode="HTML")
        return

    basicos = [
        "🌎 Comandos básicos",
        "/help o /ayuda — Muestra esta ayuda.",
        "/id — Muestra tus datos de Telegram y el ID del chat.",
    ]
    monitor = None
    if chat and chat.type in {"group", "supergroup"}:
        try:
            monitor = await asyncio.to_thread(obtener_monitor_autorizado_chat, chat.id)
        except Exception as error:
            print("Error verificando acceso para la ayuda:", type(error).__name__, flush=True)
            basicos.append("No pude verificar el acceso del grupo. Probá más tarde.")
        else:
            if monitor:
                basicos.append(f"/batallas — Muestra las batallas activas de {monitor['name']}.")
                basicos.append(f"/difundir — Prepara un texto con las órdenes activas de {monitor['name']}.")
            else:
                basicos.append("Las consultas de batallas solo están disponibles en grupos habilitados.")
    else:
        basicos.append("Las consultas de batallas solo están disponibles en grupos habilitados.")
    if dueno:
        basicos.append("Para ver la ayuda de administración, mandame /help por privado.")
    await update.message.reply_text("\n".join(basicos))


async def autorizar(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        monitor = resolver_monitor_contexto(update)

        if not es_admin(update, monitor["id"]):
            await update.message.reply_text(
                "⛔ Este comando está reservado a administradores."
            )
            return

        telegram_user_id = None
        telegram_username = None

        if context.args and context.args[0].isdigit():
            telegram_user_id = int(context.args[0])
            telegram_username = context.args[1] if len(context.args) > 1 else None
        elif (
            update.message
            and update.message.reply_to_message
            and update.message.reply_to_message.from_user
        ):
            usuario = update.message.reply_to_message.from_user
            telegram_user_id = int(usuario.id)
            telegram_username = (
                f"@{usuario.username}"
                if usuario.username
                else None
            )

        if telegram_user_id is None:
            await update.message.reply_text(
                "Uso:\n"
                "/autorizar <User ID> [@usuario]\n"
                "o respondé al mensaje de la persona con /autorizar."
            )
            return

        guardar_admin(
            monitor["id"],
            telegram_user_id,
            telegram_username,
        )

        await update.message.reply_text(
            "✅ Usuario autorizado para administrar órdenes\n\n"
            f"País: {monitor['name']}\n"
            f"User ID: {telegram_user_id}"
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /autorizar\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def desautorizar(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        monitor = resolver_monitor_contexto(update)

        if not es_admin(update, monitor["id"]):
            await update.message.reply_text(
                "⛔ Este comando está reservado a administradores."
            )
            return

        telegram_user_id = None

        if context.args and context.args[0].isdigit():
            telegram_user_id = int(context.args[0])
        elif (
            update.message
            and update.message.reply_to_message
            and update.message.reply_to_message.from_user
        ):
            telegram_user_id = int(
                update.message.reply_to_message.from_user.id
            )

        if telegram_user_id is None:
            await update.message.reply_text(
                "Uso:\n"
                "/desautorizar <User ID>\n"
                "o respondé al mensaje de la persona con /desautorizar."
            )
            return
        quitado = quitar_admin(monitor["id"], telegram_user_id)

        if not quitado:
            await update.message.reply_text(
                "⚠️ No se quitó el permiso. Puede que el usuario no "
                "sea administrador o que sea el último administrador activo."
            )
            return

        await update.message.reply_text(
            "✅ Permiso de administrador quitado\n\n"
            f"País: {monitor['name']}\n"
            f"User ID: {telegram_user_id}"
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /desautorizar\n\n"
            f"{type(exc).__name__}: {exc}"
        )

async def mostrar_id(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    user_id = (
        update.effective_user.id
        if update.effective_user
        else None
    )
    chat_id = (
        update.effective_chat.id
        if update.effective_chat
        else None
    )

    await update.message.reply_text(
        "🆔 Datos de Telegram\n\n"
        f"User ID: {user_id}\n"
        f"Chat ID: {chat_id}"
    )


async def orden(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        monitor = resolver_monitor_contexto(update)

        if not es_admin(update, monitor["id"]):
            await update.message.reply_text(
                "⛔ Este comando está reservado a administradores."
            )
            return

        if len(context.args) < 2:
            await update.message.reply_text(
                "Uso:\n"
                "/orden Chile defensor\n"
                "/orden Chile atacante"
            )
            return

        regla = normalizar_regla_orden(context.args[-1])

        if regla is None:
            await update.message.reply_text(
                "La orden debe terminar en:\n"
                "defensor o atacante\n\n"
                "También podés usar: def, defender, ataque o attacker."
            )
            return

        nombre = " ".join(context.args[:-1])
        country_id = resolver_pais_orden(nombre)

        if country_id is None:
            await update.message.reply_text(
                f"❌ No encontré el país: {nombre}"
            )
            return

        if country_id == monitor["erepublik_country_id"]:
            await update.message.reply_text(
                "❌ No corresponde cargar una regla contra "
                "el propio país monitoreado."
            )
            return

        guardar_orden(
            monitor["id"],
            country_id,
            regla,
            update.effective_user.id,
        )

        await update.message.reply_text(
            "✅ Orden persistente actualizada\n\n"
            f"{nombre_pais(country_id)} → gana {regla}"
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /orden\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def sinorden(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        monitor = resolver_monitor_contexto(update)

        if not es_admin(update, monitor["id"]):
            await update.message.reply_text(
                "⛔ Este comando está reservado a administradores."
            )
            return

        if not context.args:
            await update.message.reply_text(
                "Uso:\n/sinorden Chile"
            )
            return

        nombre = " ".join(context.args)
        country_id = resolver_pais_orden(nombre)

        if country_id is None:
            await update.message.reply_text(
                f"❌ No encontré el país: {nombre}"
            )
            return

        if not desactivar_orden(monitor["id"], country_id):
            await update.message.reply_text(
                f"{nombre_pais(country_id)} "
                "no tiene una orden activa."
            )
            return

        await update.message.reply_text(
            "✅ Orden desactivada\n\n"
            f"{nombre_pais(country_id)}"
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /sinorden\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def ordenunica(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        monitor = resolver_monitor_contexto(update)

        if not es_admin(update, monitor["id"]):
            await update.message.reply_text(
                "⛔ Este comando está reservado a administradores."
            )
            return

        if len(context.args) != 2 or not context.args[0].isdigit():
            await update.message.reply_text(
                "Uso:\n/ordenunica <ID de batalla> defensor|atacante\n"
                "Ejemplo:\n/ordenunica 123456 defensor"
            )
            return

        regla = normalizar_regla_orden(context.args[1])
        if regla is None:
            await update.message.reply_text(
                "La orden debe ser defensor o atacante."
            )
            return

        battle_id = int(context.args[0])
        batalla = buscar_batalla(consultar_campanas(), battle_id)
        if batalla is None:
            await update.message.reply_text(
                "❌ No encontré esa batalla entre las batallas activas."
            )
            return

        try:
            invader_id = int(batalla["inv"]["id"])
            defender_id = int(batalla["def"]["id"])
        except (KeyError, TypeError, ValueError):
            await update.message.reply_text(
                "❌ La batalla no tiene datos completos de atacante y defensor."
            )
            return

        if monitor["erepublik_country_id"] not in {invader_id, defender_id}:
            await update.message.reply_text(
                "❌ Esa batalla no incluye al país monitoreado."
            )
            return

        guardar_orden_unica(
            monitor["id"],
            battle_id,
            regla,
            update.effective_user.id,
        )

        await update.message.reply_text(
            "✅ Orden única actualizada\n\n"
            f"Batalla: {nombre_pais(invader_id)} vs {nombre_pais(defender_id)}\n"
            f"Objetivo: gana {regla}\n"
            "No modifica la orden general y se elimina cuando termine esta batalla."
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /ordenunica\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def sinordenunica(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        monitor = resolver_monitor_contexto(update)

        if not es_admin(update, monitor["id"]):
            await update.message.reply_text(
                "⛔ Este comando está reservado a administradores."
            )
            return

        if len(context.args) != 1 or not context.args[0].isdigit():
            await update.message.reply_text(
                "Uso:\n/sinordenunica <ID de batalla>"
            )
            return

        if not eliminar_orden_unica(monitor["id"], int(context.args[0])):
            await update.message.reply_text(
                "⚠️ No había una orden única cargada para esa batalla."
            )
            return

        await update.message.reply_text("✅ Orden única eliminada.")

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /sinordenunica\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def ordenes(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        monitor = resolver_monitor_contexto(update)
        reglas = obtener_reglas_campania(monitor["id"])
        ordenes_unicas = obtener_ordenes_unicas(monitor["id"])

        if not reglas and not ordenes_unicas:
            await update.message.reply_text(
                "📋 No hay órdenes activas."
            )
            return

        lineas = [
            "📋 ÓRDENES ACTIVAS",
            f"País: {monitor['name']}",
            "",
        ]

        for country_id, regla in sorted(
            reglas.items(),
            key=lambda x: nombre_pais(x[0]),
        ):
            lineas.append(
                f"• {nombre_pais(country_id)} → {regla}"
            )

        if ordenes_unicas:
            lineas.extend(["", "⏱️ ÓRDENES ÚNICAS"])
            for battle_id, regla in sorted(ordenes_unicas.items()):
                lineas.append(
                    f"• Batalla {battle_id} → {regla}"
                )

        lineas.extend([
            "",
            "💾 Guardadas en PostgreSQL.",
        ])

        await update.message.reply_text(
            "\n".join(lineas)
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /ordenes\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    monitor = resolver_monitor_contexto(update)

    await update.message.reply_text(
        "🌎 eRepublik Country Monitor\n\n"
        f"País actual: {monitor['name']}\n"
        f"Alias: /{monitor['telegram_command']}\n\n"
        "/batallas - Batallas activas\n"
        "/pais <país> - Cambia el país de este chat\n"
        "/paises - Lista países activos\n"
        "/ordenes - Órdenes actuales\n"
        "/difundir - Texto listo para difundir\n"
        "/monitor - Estado del monitor automático\n"
        "/alertas on|off|revocar - Autorizar, pausar o retirar acceso\n"
        "/intervalo N - Segundos entre revisiones\n"
        "/id - Ver IDs de Telegram\n"
        "/estado - Estado del bot"
    )


async def estado(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        monitor = resolver_monitor_contexto(update)
        reglas = obtener_reglas_campania(monitor["id"])
        config = obtener_config_monitor(monitor["id"])

        await update.message.reply_text(
            "✅ Bot funcionando\n\n"
            f"País monitoreado: "
            f"{monitor['name']} "
            f"({monitor['erepublik_country_id']})\n"
            f"Alias: /{monitor['telegram_command']}\n"
            f"Órdenes activas: {len(reglas)}\n"
            "Persistencia: PostgreSQL ✅\n"
            f"Monitor automático: "
            f"{'✅' if config['enabled'] else '⏸️'}\n"
            f"Intervalo: {formatear_intervalo(config['interval'])}\n\n"
            "Empate de división → defensor\n"
            "Empate de score total → neutral"
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /estado\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def mostrar_batallas(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    monitor_id=None,
    solo_lectura=False,
):
    try:
        monitor = (
            obtener_monitor_por_id(monitor_id)
            if monitor_id is not None
            else resolver_monitor_contexto(update)
        )
        reglas = obtener_reglas_campania(monitor["id"])
        data = consultar_campanas()
        batallas = buscar_batallas_pais(
            data,
            monitor["erepublik_country_id"],
        )
        if not solo_lectura:
            limpiar_ordenes_unicas(
                monitor["id"],
                [item["battle_id"] for item in batallas],
            )
        ordenes_unicas = obtener_ordenes_unicas(monitor["id"])

        if not batallas:
            await update.message.reply_text(
                f"{monitor['name']} "
                "no tiene batallas activas."
            )
            return

        bloques = [
            formatear_batalla_pais(
                item,
                reglas,
                ordenes_unicas,
            )
            for item in batallas
        ]

        mensaje = (
            f"🌎 <b>BATALLAS DE "
            f"{html.escape(monitor['name'].upper())}</b>\n"
            f"Activas: {len(batallas)}\n\n"
            + "\n\n".join(bloques)
            + "\n\n"
            + "ℹ️ <b>[AUTO]</b>: objetivo deducido de la "
              "regla cargada; puede estar equivocado si "
              "cambió el acuerdo."
        )

        await update.message.reply_text(
            mensaje,
            parse_mode="HTML",
            disable_web_page_preview=True,
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /batallas\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def prio(update, context):
    if not es_admin(update):
        await update.message.reply_text("🔒 Solo el dueño puede configurar la prioridad.")
        return
    try:
        monitor = resolver_monitor_contexto(update)
        if not context.args:
            battle_id = obtener_prioridad_difusion(monitor["id"])
            detalle = "Ninguna"
            if battle_id is not None:
                batallas = buscar_batallas_pais(consultar_campanas(), monitor["erepublik_country_id"])
                seleccion = next((item for item in batallas if item["battle_id"] == battle_id), None)
                if seleccion is not None:
                    detalle = f"{nombre_pais(seleccion['rival_id'])}, batalla {battle_id}"
                else:
                    detalle = "Ninguna (la batalla anterior ya no figura activa)"
            await update.message.reply_text(f"Prioridad de {monitor['name']}: {detalle}")
            return
        args = list(context.args)
        battle_id_solicitado = None
        if len(args) > 1 and args[-1].isdigit():
            battle_id_solicitado = int(args.pop())
        rival_id = resolver_pais_orden(" ".join(args))
        if rival_id is None or rival_id == monitor["erepublik_country_id"]:
            await update.message.reply_text("❌ Indicá un país rival válido. Ejemplo: /prio Chile")
            return
        batallas = buscar_batallas_pais(consultar_campanas(), monitor["erepublik_country_id"])
        candidatas = [item for item in batallas if item["rival_id"] == rival_id]
        if battle_id_solicitado is not None:
            candidatas = [item for item in candidatas if item["battle_id"] == battle_id_solicitado]
        if not candidatas:
            await update.message.reply_text(
                f"❌ No encontré una batalla activa coincidente contra {nombre_pais(rival_id)}. "
                "La prioridad no cambió."
            )
            return
        if len(candidatas) > 1:
            opciones = "\n".join(f"/prio {' '.join(args)} {item['battle_id']}" for item in candidatas)
            await update.message.reply_text(
                f"Hay varias batallas activas contra {nombre_pais(rival_id)}. Elegí una:\n{opciones}"
            )
            return
        battle_id = candidatas[0]["battle_id"]
        guardar_setting(monitor["id"], "difusion_priority_battle", battle_id)
        await update.message.reply_text(
            f"✅ Prioridad de {monitor['name']}: {nombre_pais(rival_id)}, batalla {battle_id}. "
            "Aparecerá primero en /difundir si tiene una orden activa, solo hasta que termine esta batalla."
        )
    except Exception as exc:
        print("Error configurando prioridad:", type(exc).__name__, flush=True)
        await update.message.reply_text("No pude configurar la prioridad. Probá más tarde.")


async def sinprio(update, context):
    if not es_admin(update):
        await update.message.reply_text("🔒 Solo el dueño puede configurar la prioridad.")
        return
    if context.args:
        await update.message.reply_text("Uso: /sinprio (quita la prioridad del país seleccionado).")
        return
    try:
        monitor = resolver_monitor_contexto(update)
        guardar_setting(monitor["id"], "difusion_priority_battle", "")
        await update.message.reply_text(f"✅ Prioridad de {monitor['name']} quitada. Las órdenes no cambian.")
    except Exception as exc:
        print("Error quitando prioridad:", type(exc).__name__, flush=True)
        await update.message.reply_text("No pude quitar la prioridad. Probá más tarde.")


async def difundir_ordenes(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    monitor_autorizado=None,
):
    try:
        monitor = monitor_autorizado if monitor_autorizado is not None else resolver_monitor_contexto(update)
        reglas = obtener_reglas_campania(monitor["id"])
        batallas = buscar_batallas_pais(
            consultar_campanas(),
            monitor["erepublik_country_id"],
        )
        if monitor_autorizado is None:
            limpiar_ordenes_unicas(
                monitor["id"],
                [item["battle_id"] for item in batallas],
            )
        ordenes_unicas = obtener_ordenes_unicas(monitor["id"])

        await update.message.reply_text(
            formatear_ordenes_difusion(
                batallas,
                reglas,
                ordenes_unicas,
                batalla_prioritaria=obtener_prioridad_difusion(monitor["id"]),
            )
        )
    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /difundir\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def cambiar_permiso_vacias(update, context, permitir):
    if not es_admin(update):
        await update.message.reply_text("🔒 Solo el dueño puede cambiar este permiso.")
        return
    chat = update.effective_chat
    if not chat or chat.type not in {"group", "supergroup"}:
        await update.message.reply_text("Usá este comando en el grupo donde querés cambiar el permiso.")
        return
    comando = "/permitirvacias" if permitir else "/revocarvacias"
    if context.args:
        raw = context.args[0]
        if len(context.args) != 1 or not re.fullmatch(r"[1-9][0-9]{0,15}", raw) or int(raw) >= 2**52:
            await update.message.reply_text(f"Usá {comando} <User ID> con el número que muestra /id.")
            return
        user_id = int(raw)
    else:
        mensaje = update.message.reply_to_message
        usuario = getattr(mensaje, "from_user", None)
        if not usuario or usuario.is_bot or getattr(mensaje, "sender_chat", None):
            await update.message.reply_text(
                "No pude identificar a la persona en ese mensaje. "
                f"Pedile que use /id y mandá {comando} <User ID> en este grupo."
            )
            return
        user_id = usuario.id
    try:
        await asyncio.to_thread(configurar_permiso_vacias, chat.id, user_id, permitir)
    except Exception as error:
        print("Error cambiando permiso de /vacias:", type(error).__name__, flush=True)
        await update.message.reply_text("No se pudo cambiar el permiso. Probá más tarde.")
        return
    if permitir:
        await update.message.reply_text(
            "✅ Permiso para /vacias activado solo en este grupo, hasta que lo revoques. "
            f"Tope: {LIMITE_VACIAS_POR_HORA} consultas por usuario cada 60 minutos."
        )
    else:
        await update.message.reply_text("🔒 Permiso para /vacias revocado en este grupo.")


async def mostrar_batallas_vacias(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        if len(context.args) != 2:
            await update.message.reply_text(
                "Uso: /vacias <división> <minutos>\n"
                "Ejemplo: /vacias D3 50\n"
                "Divisiones válidas: D3, D4 y A."
            )
            return

        division_id = resolver_division(context.args[0])
        if division_id is None:
            await update.message.reply_text(
                "❌ División no válida. Usá D3, D4 o A."
            )
            return

        try:
            minutos = int(context.args[1])
        except ValueError:
            await update.message.reply_text(
                "❌ Los minutos deben ser un número entero positivo."
            )
            return

        if minutos < 1:
            await update.message.reply_text(
                "❌ Los minutos deben ser un número entero positivo."
            )
            return

        if not es_admin(update):
            try:
                espera = await asyncio.to_thread(reservar_consulta_vacias, update.effective_user.id)
            except Exception as error:
                print("Error verificando límite de /vacias:", type(error).__name__, flush=True)
                await update.message.reply_text("No pude verificar el límite de /vacias. Probá más tarde.")
                return
            if espera:
                minutos_espera, segundos_espera = divmod(espera, 60)
                tiempo = f"{minutos_espera} min {segundos_espera:02d} s" if minutos_espera else f"{segundos_espera} s"
                await update.message.reply_text(
                    f"Alcanzaste el límite de {LIMITE_VACIAS_POR_HORA} consultas de /vacias en 60 minutos. "
                    f"Volvé a probar en {tiempo}."
                )
                return

        data = consultar_campanas()
        batallas = obtener_batallas_vacias(
            data,
            division_id,
            minutos,
        )

        titulo = (
            "🔎 <b>BATALLAS VACÍAS — TODOS LOS PAÍSES</b>\n"
            f"División: {DIVISIONES[division_id]} | Más de: {minutos} min\n"
            "Criterio: pared 50%-50%, 100%-0% o 0%-100%\n"
        )

        if not batallas:
            await update.message.reply_text(
                titulo + "\nNo encontré rondas que cumplan esos criterios.",
                parse_mode="HTML",
            )
            return

        filas = []
        for item in batallas:
            atacante = html.escape(nombre_pais(item["invader_id"]))
            defensor = html.escape(nombre_pais(item["defender_id"]))
            url = f"{EREPUBLIK_BASE_URL}/en/military/battlefield/{item['battle_id']}"
            filas.append(
                f"⚔️ <a href=\"{url}\">{atacante}</a> "
                f"vs 🛡️ {defensor} "
                f"(ID {item['battle_id']})\n"
                f"{DIVISIONES[division_id]} "
                f"{formatear_porcentaje(item['division']['percentage'])}% - "
                f"{formatear_porcentaje(100 - item['division']['percentage'])}% | "
                f"Lado sin dominio: "
                f"{html.escape(formatear_lado_sin_dominio(item['division'], item['invader_id'], item['defender_id']))} | "
                f"Antigüedad: {formatear_antiguedad(item['antiguedad_segundos'])}"
            )

        await update.message.reply_text(
            titulo + f"\nEncontradas: {len(filas)}\n\n" + "\n\n".join(filas),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /vacias\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def test(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        data = consultar_campanas()
        batalla = buscar_batalla(
            data,
            BATTLE_ID_TEST,
        )

        if batalla is None:
            raise ValueError(
                f"No encontré la batalla {BATTLE_ID_TEST}."
            )

        invader_id = int(
            batalla.get("inv", {})["id"]
        )
        defender_id = int(
            batalla.get("def", {})["id"]
        )

        await update.message.reply_text(
            "🧪 BATALLA DE CONTROL\n\n"
            f"Battle ID: {BATTLE_ID_TEST}\n"
            f"🛡️ {nombre_pais(defender_id)}\n"
            f"⚔️ {nombre_pais(invader_id)}"
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /test\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def monitor_status(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        monitor = resolver_monitor_contexto(update)
        config = await asyncio.to_thread(obtener_config_envio, monitor["id"])
        last_check = config["last_check"] or "todavía sin revisión"
        last_error = config["last_error"] or "ninguno"
        chat_id = config["chat_id"]
        destino = str(chat_id) if chat_id else "sin configurar"
        if config["destino_heredado"]:
            destino += " (destino anterior de Argentina)"
        entrega = obtener_setting(monitor["id"], "last_report_sent", "") or ""
        prefijo = f"{chat_id} "
        ultimo_envio = entrega[len(prefijo):] if chat_id and entrega.startswith(prefijo) else "sin envío registrado a este destino"
        entrega_error = obtener_setting(monitor["id"], "last_delivery_error", "") or ""
        error_envio = entrega_error[len(prefijo):] if entrega_error.startswith(prefijo) else "ninguno"
        if not chat_id:
            error_envio = "sin destino; no se programan envíos"
        elif config["conflicto_destino"]:
            error_envio = f"destino compartido con {config['conflicto_destino']}; envío bloqueado"
        elif update.effective_chat and chat_id != update.effective_chat.id:
            destino += " (otro chat)"

        await update.message.reply_text(
            "📡 MONITOR AUTOMÁTICO\n\n"
            f"País: {monitor['name']}\n"
            f"Estado: {'ACTIVO ✅' if config['enabled'] else 'PAUSADO ⏸️'}\n"
            f"Intervalo: {formatear_intervalo(config['interval'])}\n"
            f"Chat de alertas: {destino}\n"
            f"Última revisión: {last_check}\n"
            f"Último error de revisión: {last_error}\n"
            f"Último reporte enviado: {ultimo_envio}\n"
            f"Último error de envío: {error_envio}\n\n"
            "El chequeo periódico se envía al chat configurado y "
            "muestra primero las batallas con objetivo PERDER, luego "
            "las de GANAR y finalmente las que no tienen orden. "
            "Las alertas especiales solo se generan para batallas con "
            "una orden activa."
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /monitor\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def alertas(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        monitor = resolver_monitor_contexto(update)

        if not es_admin(update, monitor["id"]):
            await update.message.reply_text(
                "⛔ Este comando está reservado a administradores."
            )
            return

        accion = context.args[0].lower() if context.args else ""
        if accion not in {"on", "off", "revocar"}:
            await update.message.reply_text(
                "Uso:\n/alertas on (autoriza este chat y envía reportes)"
                "\n/alertas off (pausa reportes, mantiene las consultas)"
                "\n/alertas revocar (quita las consultas y los reportes del grupo de este país)"
            )
            return

        if accion == "on":
            if not update.effective_chat:
                await update.message.reply_text("Abrí el chat de destino antes de activar las alertas.")
                return
            conflicto = await asyncio.to_thread(
                configurar_destino_monitor, monitor["id"], update.effective_chat.id
            )
            if conflicto:
                await update.message.reply_text(
                    f"⛔ Este chat ya es destino de {conflicto}. No cambié las alertas. "
                    "Para separar los reportes, configurá cada país en su propio chat."
                )
                return
            await update.message.reply_text(
                f"✅ Este chat queda autorizado para las consultas y alertas de {monitor['name']}."
            )
        elif accion == "revocar":
            await asyncio.to_thread(revocar_destino_monitor, monitor["id"])
            await update.message.reply_text(f"🔒 Acceso del grupo y alertas de {monitor['name']} revocados.")
        else:
            await asyncio.to_thread(guardar_setting, monitor["id"], "alerts_enabled", "false")
            await update.message.reply_text(f"⏸️ Alertas automáticas de {monitor['name']} pausadas.")

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /alertas\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def intervalo(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        monitor = resolver_monitor_contexto(update)

        if not es_admin(update, monitor["id"]):
            await update.message.reply_text(
                "⛔ Este comando está reservado a administradores."
            )
            return

        if not context.args:
            await update.message.reply_text(
                f"Uso: /intervalo N\n"
                f"Mínimo {formatear_intervalo(MIN_MONITOR_INTERVAL_SECONDS)}, "
                f"máximo {formatear_intervalo(MAX_MONITOR_INTERVAL_SECONDS)}."
            )
            return

        try:
            segundos = int(context.args[0])
        except ValueError:
            await update.message.reply_text(
                "❌ El intervalo debe ser un número entero."
            )
            return

        if not (
            MIN_MONITOR_INTERVAL_SECONDS
            <= segundos
            <= MAX_MONITOR_INTERVAL_SECONDS
        ):
            await update.message.reply_text(
                f"❌ Usá entre "
                f"{formatear_intervalo(MIN_MONITOR_INTERVAL_SECONDS)} y "
                f"{formatear_intervalo(MAX_MONITOR_INTERVAL_SECONDS)}."
            )
            return

        guardar_setting(
            monitor["id"],
            "monitor_interval_seconds",
            segundos,
        )

        await update.message.reply_text(
            f"✅ Intervalo actualizado: {formatear_intervalo(segundos)}."
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /intervalo\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def chequear(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        monitor = resolver_monitor_contexto(update)

        if not es_admin(update, monitor["id"]):
            await update.message.reply_text(
                "⛔ Este comando está reservado a administradores."
            )
            return

        resultado = await asyncio.to_thread(
            evaluar_monitor_sync,
            monitor["id"],
        )

        if not resultado["checked"]:
            await update.message.reply_text(
                "⏸️ El monitor está pausado."
            )
            return

        await update.message.reply_text(
            "✅ Revisión manual completada\n\n"
            f"País: {monitor['name']}\n"
            f"Batallas con orden: "
            f"{resultado.get('relevant_battles', 0)}\n"
            f"Cambios detectados: "
            f"{len(resultado['events'])}"
        )

        for bloque in formatear_bloques_eventos(
            monitor,
            resultado["events"],
        ):
            await update.message.reply_text(
                bloque,
                parse_mode="HTML",
                disable_web_page_preview=True,
            )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /chequear\n\n"
            f"{type(exc).__name__}: {exc}"
        )


def formatear_lista_paises_activos():
    monitores = obtener_monitores_activos()
    if not monitores:
        return "📭 No hay países activos configurados."

    lineas = [
        "🌎 PAÍSES ACTIVOS",
        "",
        "Usá /pais <país> para fijar el contexto de este chat.",
        "",
    ]

    for monitor in monitores:
        lineas.append(
            f"• {monitor['name']} "
            f"({monitor['erepublik_country_id']}) "
            f"→ /{monitor['telegram_command']}"
        )

    return "\n".join(lineas)


async def pais(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        if not context.args:
            monitor = resolver_monitor_contexto(update)
            await update.message.reply_text(
                "📌 País actual del chat\n\n"
                f"{monitor['name']} "
                f"({monitor['erepublik_country_id']})\n"
                f"Alias: /{monitor['telegram_command']}\n\n"
                "Usá /pais <país> para cambiarlo o /pais reset "
                "para volver al país por defecto."
            )
            return

        buscado = " ".join(context.args)

        if buscado.strip().lower() in {"reset", "default", "base", "limpiar"}:
            if update.effective_chat:
                await asyncio.to_thread(
                    borrar_preferencia_chat,
                    update.effective_chat.id,
                )
            await update.message.reply_text(
                "✅ Se volvió al país por defecto para este chat."
            )
            return

        monitor = resolver_monitor_por_texto(buscado)

        if monitor is None:
            await update.message.reply_text(
                f"❌ No encontré un país activo para: {buscado}"
            )
            return

        if update.effective_chat:
            await asyncio.to_thread(
                guardar_preferencia_chat,
                update.effective_chat.id,
                monitor["id"],
            )

        await update.message.reply_text(
            "✅ País seleccionado para este chat\n\n"
            f"{monitor['name']} "
            f"({monitor['erepublik_country_id']})\n"
            f"Alias: /{monitor['telegram_command']}"
        )

    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /pais\n\n"
            f"{type(exc).__name__}: {exc}"
        )


async def paises(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    try:
        if context.args:
            buscado = " ".join(context.args)
            monitor = resolver_monitor_por_texto(buscado)

            if monitor is None:
                await update.message.reply_text(
                    f"❌ No encontré un país activo para: {buscado}"
                )
                return

            if update.effective_chat:
                await asyncio.to_thread(
                    guardar_preferencia_chat,
                    update.effective_chat.id,
                    monitor["id"],
                )

            await update.message.reply_text(
                "✅ País seleccionado para este chat\n\n"
                f"{monitor['name']} "
                f"({monitor['erepublik_country_id']})\n"
                f"Alias: /{monitor['telegram_command']}"
            )
            return

        await update.message.reply_text(
            formatear_lista_paises_activos()
        )
    except Exception as exc:
        await update.message.reply_text(
            "❌ Error en /paises\n\n"
            f"{type(exc).__name__}: {exc}"
        )


# ============================================================
# MAIN
# ============================================================

def comando_restringido(comando, callback, monitor_alias=None):
    """Apply the access policy to all registered handlers, including generated aliases."""
    async def ejecutar(update, context):
        if not update.message:
            return

        if comando in {"id", "help", "ayuda", "start"} or es_admin(update):
            return await callback(update, context)

        chat = update.effective_chat
        usuario = update.effective_user
        if comando == "vacias" and usuario and chat and chat.type in {"group", "supergroup"}:
            try:
                permitido = await asyncio.to_thread(tiene_permiso_vacias, chat.id, usuario.id)
            except Exception as error:
                print("Error verificando permiso de /vacias:", type(error).__name__, flush=True)
                await update.message.reply_text("No pude verificar el acceso. Probá más tarde.")
                return
            if permitido:
                return await callback(update, context)

        if chat and chat.type in {"group", "supergroup"} and (
            comando in {"batallas", "difundir"} or monitor_alias is not None
        ):
            try:
                monitor = await asyncio.to_thread(obtener_monitor_autorizado_chat, chat.id)
            except Exception as error:
                print("Error verificando acceso:", type(error).__name__, flush=True)
                await update.message.reply_text("No pude verificar el acceso. Probá más tarde.")
                return
            if monitor:
                if comando == "difundir":
                    return await callback(update, context, monitor_autorizado=monitor)
                if monitor_alias is None or monitor_alias == monitor["id"]:
                    # Use the licensed country, never a chat preference or an argument.
                    return await mostrar_batallas(
                        update, context, monitor_id=monitor["id"], solo_lectura=True
                    )

        await update.message.reply_text("🔒 Función reservada al dueño o no habilitada para este chat.")

    return ejecutar


def main():
    token = os.getenv("TELEGRAM_TOKEN")
    if not token or not token.strip():
        print("Falta TELEGRAM_TOKEN; corregí los secretos antes de reiniciar.", flush=True)
        raise SystemExit(78)
    if obtener_id_dueno() is None:
        print("Falta un BOT_OWNER_TELEGRAM_ID válido en los secretos del repositorio.", flush=True)
        raise SystemExit(78)
    if not os.getenv("DATABASE_URL", "").strip():
        print("Falta DATABASE_URL; corregí los secretos antes de reiniciar.", flush=True)
        raise SystemExit(78)

    monitor = obtener_monitor_actual()
    asegurar_esquema_monitor()
    aplicar_alta_inicial_de_paises()

    app = (
        Application
        .builder()
        .token(token.strip())
        .post_init(post_init)
        .post_stop(post_shutdown)
        .post_shutdown(post_shutdown)
        .build()
    )

    handlers = [
        ("help", help_command),
        ("ayuda", help_command),
        ("start", help_command),
        ("estado", estado),
        ("id", mostrar_id),
        ("pais", pais),
        ("paises", paises),
        ("orden", orden),
        ("sinorden", sinorden),
        ("ordenunica", ordenunica),
        ("sinordenunica", sinordenunica),
        ("ordenes", ordenes),
        ("difundir", difundir_ordenes),
        ("prio", prio),
        ("sinprio", sinprio),
        ("test", test),
        ("batallas", mostrar_batallas),
        ("vacias", mostrar_batallas_vacias),
        ("permitirvacias", partial(cambiar_permiso_vacias, permitir=True)),
        ("revocarvacias", partial(cambiar_permiso_vacias, permitir=False)),
        ("monitor", monitor_status),
        ("alertas", alertas),
        ("intervalo", intervalo),
        ("chequear", chequear),
    ]

    for command, callback in handlers:
        app.add_handler(
            CommandHandler(command, comando_restringido(command, callback))
        )

    registered = {command for command, _ in handlers}
    for country in obtener_monitores_activos():
        alias = country["telegram_command"].strip().lower()
        if (
            alias
            and alias not in registered
            and re.fullmatch(r"[a-z0-9_]{1,32}", alias)
        ):
            app.add_handler(
                CommandHandler(
                    alias,
                    comando_restringido(
                        alias,
                        partial(mostrar_batallas, monitor_id=country["id"]),
                        monitor_alias=country["id"],
                    ),
                )
            )
            registered.add(alias)

    print(
        "eRepublik Country Monitor iniciado "
        f"para {monitor['name']} "
        f"({monitor['erepublik_country_id']})"
    )

    from telegram.error import InvalidToken

    try:
        app.run_polling(bootstrap_retries=3)
    except InvalidToken:
        print("Telegram rechazó el token; corregí TELEGRAM_TOKEN antes de reiniciar.", flush=True)
        raise SystemExit(78) from None


if __name__ == "__main__":
    main()
