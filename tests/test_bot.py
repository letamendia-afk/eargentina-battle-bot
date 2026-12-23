import asyncio
import sys
import threading
import types
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

telegram = types.ModuleType("telegram")
telegram.Update = type("Update", (), {})

telegram_ext = types.ModuleType("telegram.ext")
telegram_ext.Application = type("Application", (), {})
telegram_ext.CommandHandler = type("CommandHandler", (), {})
telegram_ext.ContextTypes = types.SimpleNamespace(DEFAULT_TYPE=object())
telegram.ext = telegram_ext

psycopg = types.ModuleType("psycopg")
psycopg.connect = lambda *args, **kwargs: None

requests = types.ModuleType("requests")
requests.get = lambda *args, **kwargs: None

sys.modules.setdefault("telegram", telegram)
sys.modules.setdefault("telegram.ext", telegram_ext)
sys.modules.setdefault("psycopg", psycopg)
sys.modules.setdefault("requests", requests)

import bot


class OwnerAccessTest(unittest.IsolatedAsyncioTestCase):
    async def test_difundir_responde_con_texto_compacto(self):
        self.update.effective_chat = types.SimpleNamespace(id=987654321, type="private")
        self.update.effective_user = types.SimpleNamespace(id=987654321)
        with (
            patch.object(bot, "resolver_monitor_contexto", return_value=self.brazil),
            patch.object(bot, "obtener_reglas_campania", return_value={}),
            patch.object(bot, "consultar_campanas", return_value=[]),
            patch.object(bot, "buscar_batallas_pais", return_value=[{"battle_id": 1, "rival_id": 64}]),
            patch.object(bot, "limpiar_ordenes_unicas"),
            patch.object(bot, "obtener_ordenes_unicas", return_value={}),
            patch.object(bot, "obtener_prioridad_difusion", return_value=None),
            patch.object(bot, "datos_visuales_batalla", return_value={"objetivo": "PERDER"}),
        ):
            await bot.comando_restringido("difundir", bot.difundir_ordenes)(self.update, self.context)

        self.reply.assert_awaited_once_with("ORDENES\n🇨🇱 Chile — SE PIERDE")

    async def test_difundir_member_uses_only_the_authorized_country_read_only(self):
        self.context.args = ["Argentina"]
        with (
            patch.object(bot, "obtener_monitor_autorizado_chat", return_value=self.brazil) as allowed,
            patch.object(bot, "resolver_monitor_contexto") as preference,
            patch.object(bot, "obtener_reglas_campania", return_value={}) as rules,
            patch.object(bot, "consultar_campanas", return_value=[]) as campaigns,
            patch.object(bot, "buscar_batallas_pais", return_value=[{"battle_id": 1, "rival_id": 64}]) as search,
            patch.object(bot, "limpiar_ordenes_unicas") as cleanup,
            patch.object(bot, "obtener_ordenes_unicas", return_value={}) as overrides,
            patch.object(bot, "obtener_prioridad_difusion", return_value=1) as priority,
            patch.object(bot, "datos_visuales_batalla", return_value={"objetivo": "PERDER"}),
        ):
            await bot.comando_restringido("difundir", bot.difundir_ordenes)(self.update, self.context)

        allowed.assert_called_once_with(self.group.id)
        rules.assert_called_once_with(2)
        search.assert_called_once_with(campaigns.return_value, 9)
        overrides.assert_called_once_with(2)
        priority.assert_called_once_with(2)
        preference.assert_not_called()
        cleanup.assert_not_called()
        self.reply.assert_awaited_once_with("ORDENES\n\n⚠️ PRIO: 🇨🇱 CHILE - SE PIERDE ⚠️")

    async def test_priority_commands_only_owner_and_country_scoped(self):
        route = bot.comando_restringido("prio", bot.prio)
        clear = bot.comando_restringido("sinprio", bot.sinprio)
        self.context.args = ["Chile"]
        with (
            patch.object(bot, "resolver_monitor_contexto", return_value=self.brazil) as monitor,
            patch.object(bot, "guardar_setting") as save,
            patch.object(bot, "obtener_prioridad_difusion", return_value=123456) as read,
            patch.object(bot, "consultar_campanas", return_value={123456: {"inv": {"id": 9}, "def": {"id": 64}}}),
        ):
            await route(self.update, self.context)
            self.context.args = []
            await clear(self.update, self.context)
            save.assert_not_called()
            monitor.assert_not_called()
            self.update.effective_user = types.SimpleNamespace(id=987654321)
            self.context.args = ["Brazil"]
            await route(self.update, self.context)
            save.assert_not_called()
            self.context.args = ["Chile"]
            await route(self.update, self.context)
            save.assert_called_once_with(2, "difusion_priority_battle", 123456)
            self.context.args = []
            await route(self.update, self.context)
            read.assert_called_once_with(2)
            self.assertIn("Chile", self.reply.await_args.args[0])
            await clear(self.update, self.context)
            save.assert_called_with(2, "difusion_priority_battle", "")

    async def test_priority_requires_active_battle_and_explicit_choice_if_ambiguous(self):
        self.update.effective_user = types.SimpleNamespace(id=987654321)
        route = bot.comando_restringido("prio", bot.prio)
        campaigns = {
            123456: {"inv": {"id": 9}, "def": {"id": 64}},
            123457: {"inv": {"id": 64}, "def": {"id": 9}},
            123458: {"inv": {"id": 27}, "def": {"id": 64}},
        }
        with (
            patch.object(bot, "resolver_monitor_contexto", return_value=self.brazil),
            patch.object(bot, "guardar_setting") as save,
            patch.object(bot, "consultar_campanas", return_value=campaigns),
            patch.object(bot, "obtener_prioridad_difusion", return_value=123455),
        ):
            self.context.args = ["Italy"]
            await route(self.update, self.context)
            self.assertIn("No encontré", self.reply.await_args.args[0])
            self.context.args = ["Chile"]
            await route(self.update, self.context)
            self.assertIn("/prio Chile 123456", self.reply.await_args.args[0])
            self.assertIn("/prio Chile 123457", self.reply.await_args.args[0])
            self.assertNotIn("123458", self.reply.await_args.args[0])
            self.context.args = ["Chile", "123458"]
            await route(self.update, self.context)
            save.assert_not_called()
            self.context.args = []
            await route(self.update, self.context)
            self.assertIn("Ninguna", self.reply.await_args.args[0])
            self.context.args = ["Chile", "123456"]
            await route(self.update, self.context)
            save.assert_called_once_with(2, "difusion_priority_battle", 123456)

    async def test_difundir_denies_unauthorized_group_and_member_private(self):
        callback = AsyncMock()
        route = bot.comando_restringido("difundir", callback)
        with patch.object(bot, "obtener_monitor_autorizado_chat", return_value=None) as allowed:
            await route(self.update, self.context)
            self.update.effective_chat = types.SimpleNamespace(id=12, type="private")
            await route(self.update, self.context)
        callback.assert_not_awaited()
        allowed.assert_called_once_with(self.group.id)
        self.assertEqual(self.reply.await_count, 2)

    def setUp(self):
        owner = patch.dict(bot.os.environ, {"BOT_OWNER_TELEGRAM_ID": "987654321"})
        owner.start()
        self.addCleanup(owner.stop)
        self.member = types.SimpleNamespace(id=12)
        self.reply = AsyncMock()
        self.group = types.SimpleNamespace(id=-100001, type="supergroup")
        self.update = types.SimpleNamespace(
            effective_user=self.member, effective_chat=self.group,
            message=types.SimpleNamespace(reply_text=self.reply),
        )
        self.context = types.SimpleNamespace(args=[])
        self.brazil = {"id": 2, "name": "Brazil", "erepublik_country_id": 9}

    async def test_group_help_only_lists_basic_commands_even_when_owner_asks(self):
        with patch.object(bot, "obtener_monitor_autorizado_chat", return_value=self.brazil):
            route = bot.comando_restringido("help", bot.help_command)
            await route(self.update, self.context)
            self.assertIn("/batallas — Muestra las batallas activas de Brazil", self.reply.await_args.args[0])
            self.assertIn("/difundir", self.reply.await_args.args[0])
            self.assertNotIn("/alertas", self.reply.await_args.args[0])
            self.assertNotIn("/vacias", self.reply.await_args.args[0])
            self.update.effective_user = types.SimpleNamespace(id=987654321)
            await route(self.update, self.context)
            self.assertIn("por privado", self.reply.await_args.args[0])
            self.assertNotIn("/vacias", self.reply.await_args.args[0])

    async def test_unlicensed_help_does_not_offer_battle_queries(self):
        with patch.object(bot, "obtener_monitor_autorizado_chat", return_value=None):
            route = bot.comando_restringido("ayuda", bot.help_command)
            await route(self.update, self.context)
        self.assertIn("grupos habilitados", self.reply.await_args.args[0])
        self.assertNotIn("/batallas", self.reply.await_args.args[0])
        self.assertNotIn("/difundir", self.reply.await_args.args[0])

    async def test_vacias_delegation_is_scoped_to_user_chat_and_command(self):
        callback = AsyncMock()
        route = bot.comando_restringido("vacias", callback)
        with patch.object(bot, "tiene_permiso_vacias", side_effect=lambda chat, user: (chat, user) == (-100001, 12)):
            await route(self.update, self.context)
            callback.assert_awaited_once_with(self.update, self.context)
            callback.reset_mock()
            await bot.comando_restringido("alertas", callback)(self.update, self.context)
            await bot.comando_restringido("permitirvacias", callback)(self.update, self.context)
            self.update.effective_user = types.SimpleNamespace(id=13)
            await route(self.update, self.context)
            self.update.effective_user = self.member
            self.update.effective_chat = types.SimpleNamespace(id=-100002, type="group")
            await route(self.update, self.context)
            self.update.effective_chat = types.SimpleNamespace(id=12, type="private")
            await route(self.update, self.context)
            callback.assert_not_awaited()

    async def test_vacias_limits_delegated_lookups_for_the_same_user_across_groups(self):
        route = bot.comando_restringido("vacias", bot.mostrar_batallas_vacias)
        self.context.args = ["D3", "50"]
        with (
            patch.object(bot, "tiene_permiso_vacias", return_value=True),
            patch.object(bot, "reservar_consulta_vacias", side_effect=[0] * 5 + [61]) as reserve,
            patch.object(bot, "consultar_campanas", return_value=[]) as campaigns,
        ):
            for _ in range(5):
                await route(self.update, self.context)
            self.update.effective_chat = types.SimpleNamespace(id=-100002, type="group")
            await route(self.update, self.context)

        self.assertEqual(campaigns.call_count, 5)
        self.assertEqual([call.args for call in reserve.call_args_list], [(12,)] * 6)
        self.assertIn("5 consultas", self.reply.await_args.args[0])
        self.assertIn("1 min 01 s", self.reply.await_args.args[0])

    async def test_vacias_owner_and_invalid_arguments_do_not_use_quota(self):
        route = bot.comando_restringido("vacias", bot.mostrar_batallas_vacias)
        with (
            patch.object(bot, "tiene_permiso_vacias", return_value=True),
            patch.object(bot, "reservar_consulta_vacias") as reserve,
            patch.object(bot, "consultar_campanas", return_value=[]) as campaigns,
        ):
            await route(self.update, self.context)
            self.assertIn("Uso:", self.reply.await_args.args[0])
            self.update.effective_user = types.SimpleNamespace(id=987654321)
            self.context.args = ["D3", "50"]
            await route(self.update, self.context)

        reserve.assert_not_called()
        campaigns.assert_called_once_with()

    async def test_vacias_stops_if_database_cannot_confirm_quota(self):
        route = bot.comando_restringido("vacias", bot.mostrar_batallas_vacias)
        self.context.args = ["D3", "50"]
        with (
            patch.object(bot, "tiene_permiso_vacias", return_value=True),
            patch.object(bot, "reservar_consulta_vacias", side_effect=RuntimeError),
            patch.object(bot, "consultar_campanas") as campaigns,
        ):
            await route(self.update, self.context)
        campaigns.assert_not_called()
        self.assertIn("No pude verificar el límite", self.reply.await_args.args[0])

    async def test_only_owner_can_grant_and_revoke_vacias_by_reply(self):
        self.update.message.reply_to_message = types.SimpleNamespace(
            from_user=types.SimpleNamespace(id=12, is_bot=False)
        )
        with patch.object(bot, "configurar_permiso_vacias") as save:
            await bot.cambiar_permiso_vacias(self.update, self.context, True)
            save.assert_not_called()
            self.update.effective_user = types.SimpleNamespace(id=987654321)
            await bot.cambiar_permiso_vacias(self.update, self.context, True)
            save.assert_called_once_with(-100001, 12, True)
            self.assertIn("hasta que lo revoques", self.reply.await_args.args[0])
            await bot.cambiar_permiso_vacias(self.update, self.context, False)
            save.assert_called_with(-100001, 12, False)

    async def test_owner_can_use_id_when_telegram_does_not_supply_reply_author(self):
        self.update.message.reply_to_message = None
        self.context.args = ["3456789012"]
        with patch.object(bot, "configurar_permiso_vacias") as save:
            await bot.cambiar_permiso_vacias(self.update, self.context, True)
            save.assert_not_called()
            self.update.effective_user = types.SimpleNamespace(id=987654321)
            await bot.cambiar_permiso_vacias(self.update, self.context, True)
            save.assert_called_once_with(-100001, 3456789012, True)
            await bot.cambiar_permiso_vacias(self.update, self.context, False)
            save.assert_called_with(-100001, 3456789012, False)

    async def test_vacias_grant_rejects_chat_id_and_explains_missing_reply_author(self):
        self.update.effective_user = types.SimpleNamespace(id=987654321)
        self.update.message.reply_to_message = None
        with patch.object(bot, "configurar_permiso_vacias") as save:
            self.context.args = ["-100001"]
            await bot.cambiar_permiso_vacias(self.update, self.context, True)
            self.assertIn("<User ID>", self.reply.await_args.args[0])
            self.context.args = []
            await bot.cambiar_permiso_vacias(self.update, self.context, True)
            self.assertIn("No pude identificar", self.reply.await_args.args[0])
            save.assert_not_called()

    async def test_only_owner_reaches_configuring_commands_even_in_paid_group(self):
        callback = AsyncMock()
        route = bot.comando_restringido("alertas", callback)
        await route(self.update, self.context)
        callback.assert_not_awaited()
        self.update.effective_user = types.SimpleNamespace(id=987654321)
        await route(self.update, self.context)
        callback.assert_awaited_once_with(self.update, self.context)
        self.assertTrue(bot.es_admin(self.update, 2))
        self.assertTrue(bot.es_admin(self.update, 1))

    async def test_subscriber_only_sees_licensed_country(self):
        with (
            patch.object(bot, "obtener_monitor_autorizado_chat", return_value=self.brazil),
            patch.object(bot, "mostrar_batallas", new_callable=AsyncMock) as show,
        ):
            await bot.comando_restringido("argentina", show, monitor_alias=1)(self.update, self.context)
            await bot.comando_restringido("pais", AsyncMock())(self.update, self.context)
            show.assert_not_awaited()
            await bot.comando_restringido("batallas", show)(self.update, self.context)
            show.assert_awaited_once_with(self.update, self.context, monitor_id=2, solo_lectura=True)

    async def test_unlicensed_group_and_private_chat_do_not_get_reports(self):
        with (
            patch.object(bot, "obtener_monitor_autorizado_chat", return_value=None) as entitlement,
            patch.object(bot, "mostrar_batallas", new_callable=AsyncMock) as show,
        ):
            route = bot.comando_restringido("batallas", show)
            await route(self.update, self.context)
            self.update.effective_chat = types.SimpleNamespace(id=self.member.id, type="private")
            await route(self.update, self.context)
            entitlement.assert_called_once_with(self.group.id)
            show.assert_not_awaited()

    async def test_owner_can_revoke_group(self):
        self.update.effective_user = types.SimpleNamespace(id=987654321)
        self.context.args = ["revocar"]
        with (
            patch.object(bot, "resolver_monitor_contexto", return_value=self.brazil),
            patch.object(bot, "revocar_destino_monitor") as revoke,
        ):
            await bot.alertas(self.update, self.context)
        revoke.assert_called_once_with(2)

    def test_missing_owner_is_not_an_authorization(self):
        with patch.dict(bot.os.environ, {"BOT_OWNER_TELEGRAM_ID": ""}):
            self.assertFalse(bot.es_admin(self.update))

    def test_only_argentina_keeps_legacy_delivery_and_revoked_route_stays_closed(self):
        for country, row, expected in (
            (27, [("alert_chat_id", "-100001")], -100001),
            (9, [("alert_chat_id", "-100002")], None),
            (9, [("alert_chat_id", "-100002"), ("group_access", "allowed")], -100002),
            (27, [("alert_chat_id", ""), ("group_access", "blocked")], None),
            (27, [], 987654321),
        ):
            with self.subTest(country=country, row=row):
                conn = MagicMock()
                cur = conn.__enter__.return_value.cursor.return_value.__enter__.return_value
                cur.fetchall.return_value = row
                with (
                    patch.object(bot, "conectar_db", return_value=conn),
                    patch.object(bot, "obtener_monitor_por_id", return_value={
                        **self.brazil, "erepublik_country_id": country,
                    }),
                ):
                    self.assertEqual(bot.obtener_config_monitor(2)["chat_id"], expected)


class VaciasQuotaTest(unittest.TestCase):
    def test_limit_does_not_extend_wait_and_expires_at_sixty_minutes(self):
        now = datetime(2026, 12, 21, 16, tzinfo=timezone.utc)
        cur = MagicMock()
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cur
        middle = [now - timedelta(minutes=m) for m in (50, 40, 30, 20)]
        with patch.object(bot, "conectar_db") as connect:
            connect.return_value.__enter__.return_value = conn
            first = now - timedelta(hours=1) + timedelta(microseconds=1)
            cur.fetchone.side_effect = [([first] + middle,), (now,)]
            self.assertEqual(bot.reservar_consulta_vacias(12), 1)
            self.assertEqual(cur.execute.call_count, 3)
            self.assertIn("FOR UPDATE", cur.execute.call_args_list[1].args[0])

            cur.reset_mock()
            stale = now - timedelta(hours=1)
            cur.fetchone.side_effect = [([stale] + middle,), (now,)]
            self.assertEqual(bot.reservar_consulta_vacias(12), 0)
            self.assertEqual(cur.execute.call_args.args[1], (middle + [now], 12))


class CountryMonitorTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.argentina = {"id": 1, "erepublik_country_id": 27, "name": "Argentina"}
        self.brazil = {"id": 2, "erepublik_country_id": 9, "name": "Brazil"}
        self.configs = {
            m["id"]: {
                "monitor": m, "enabled": True, "interval": 300,
                "last_check": None, "chat_id": chat, "conflicto_destino": None,
            }
            for m, chat in ((self.argentina, -10001), (self.brazil, -10002))
        }
        self.app = types.SimpleNamespace(
            bot=types.SimpleNamespace(send_message=AsyncMock()), bot_data={}
        )

    def result(self, monitor_id):
        return {
            "config": self.configs[monitor_id], "checked": True,
            "battles": [], "rules": {}, "one_time_orders": {}, "events": [],
        }

    async def test_brazil_delivers_while_argentina_check_is_blocked_then_each_gets_own_chat(self):
        ar_started = asyncio.Event()
        ar_release = threading.Event()
        ar_sent = asyncio.Event()
        br_sent = asyncio.Event()
        loop = asyncio.get_running_loop()

        def evaluate(monitor_id):
            if monitor_id == 1:
                loop.call_soon_threadsafe(ar_started.set)
                if not ar_release.wait(timeout=5):
                    raise TimeoutError("Test did not release Argentina worker")
            return self.result(monitor_id)

        async def send(**kwargs):
            if kwargs["chat_id"] == -10001:
                self.assertIn("Argentina", kwargs["text"])
                ar_sent.set()
            else:
                self.assertEqual(kwargs["chat_id"], -10002)
                self.assertIn("Brazil", kwargs["text"])
                br_sent.set()

        self.app.bot.send_message.side_effect = send
        with (
            patch.object(bot, "obtener_monitores_activos", return_value=[self.argentina, self.brazil]),
            patch.object(bot, "normalizar_intervalo_monitor"),
            patch.object(bot, "obtener_config_monitor", side_effect=self.configs.__getitem__),
            patch.object(bot, "obtener_config_envio", side_effect=self.configs.__getitem__),
            patch.object(bot, "evaluar_monitor_sync", side_effect=evaluate),
            patch.object(bot, "guardar_setting"),
        ):
            self.app.bot_data["monitor_task"] = asyncio.create_task(bot.monitor_loop(self.app))
            try:
                await asyncio.wait_for(ar_started.wait(), 2)
                await asyncio.wait_for(br_sent.wait(), 2)
                self.assertFalse(ar_sent.is_set())
                ar_release.set()
                await asyncio.wait_for(ar_sent.wait(), 2)
            finally:
                ar_release.set()
                await bot.post_shutdown(self.app)
        self.assertEqual(
            [c.kwargs["chat_id"] for c in self.app.bot.send_message.await_args_list],
            [-10002, -10001],
        )

    async def test_shared_destination_is_blocked(self):
        config = {**self.configs[2], "chat_id": -10001, "conflicto_destino": "Argentina"}
        with patch.object(bot, "guardar_estado_monitor", new_callable=AsyncMock) as save:
            await bot.enviar_reportes_monitor(self.app, config, self.result(2))
        self.app.bot.send_message.assert_not_awaited()
        self.assertIn("Destino compartido con Argentina", save.await_args.args[2])

    async def test_long_brazil_report_is_split_and_only_full_delivery_is_confirmed(self):
        report = "\n".join(f"<b>Batalla {i}</b> " + "x" * 160 for i in range(50))
        with (
            patch.object(bot, "formatear_reporte_monitor", return_value=report),
            patch.object(bot, "guardar_estado_monitor", new_callable=AsyncMock) as save,
        ):
            await bot.enviar_reportes_monitor(self.app, self.configs[2], self.result(2))
            sent = [c.kwargs for c in self.app.bot.send_message.await_args_list]
            self.assertGreater(len(sent), 1)
            self.assertEqual("\n".join(c["text"] for c in sent), report)
            self.assertTrue(all(c["chat_id"] == -10002 and len(c["text"]) <= 3600 for c in sent))
            self.assertEqual(save.await_args_list[0].args[1], "last_report_sent")

            save.reset_mock()
            self.app.bot.send_message.side_effect = [None, OSError]
            await bot.enviar_reportes_monitor(self.app, self.configs[2], self.result(2))
            self.assertEqual([c.args[1] for c in save.await_args_list], ["last_delivery_error"])

    async def test_pause_or_destination_change_during_a_check_does_not_send(self):
        for changed in ({"enabled": False}, {"chat_id": -10001}):
            with self.subTest(changed=changed):
                stop = AsyncMock(side_effect=asyncio.CancelledError)
                with (
                    patch.object(bot, "normalizar_intervalo_monitor"),
                    patch.object(bot, "obtener_config_monitor", return_value=self.configs[2]),
                    patch.object(bot, "evaluar_monitor_sync", return_value=self.result(2)),
                    patch.object(bot, "obtener_config_envio", return_value={**self.configs[2], **changed}),
                    patch.object(bot.asyncio, "sleep", new=stop),
                ):
                    with self.assertRaises(asyncio.CancelledError):
                        await bot.monitor_pais_loop(self.app, self.brazil)
                self.app.bot.send_message.assert_not_awaited()


class BotHelpersTest(unittest.TestCase):
    def test_dividir_texto_por_limite_respects_limit(self):
        texto = "\n".join(["a" * 20, "b" * 20, "c" * 20, "d" * 20])
        bloques = bot.dividir_texto_por_limite(texto, limite=45)

        self.assertGreater(len(bloques), 1)
        self.assertEqual("\n".join(bloques), texto)
        self.assertTrue(all(len(bloque) <= 45 for bloque in bloques))

    def test_monitor_debe_evaluarse_respects_timestamps(self):
        ahora = datetime(2026, 8, 27, 12, 0, tzinfo=timezone.utc)
        self.assertTrue(
            bot.monitor_debe_evaluarse(
                {"enabled": True, "last_check": None, "interval": 60},
                ahora,
            )
        )
        self.assertFalse(
            bot.monitor_debe_evaluarse(
                {
                    "enabled": True,
                    "last_check": "2026-08-27T11:59:30+00:00",
                    "interval": 60,
                },
                ahora,
            )
        )
        self.assertTrue(
            bot.monitor_debe_evaluarse(
                {
                    "enabled": True,
                    "last_check": "2026-08-27T11:58:30+00:00",
                    "interval": 60,
                },
                ahora,
            )
        )
        self.assertFalse(
            bot.monitor_debe_evaluarse(
                {"enabled": False, "last_check": None, "interval": 60},
                ahora,
            )
        )

    def test_formatear_intervalo_prefers_minutes_when_possible(self):
        self.assertEqual(bot.formatear_intervalo(60), "1 minuto")
        self.assertEqual(bot.formatear_intervalo(300), "5 minutos")
        self.assertEqual(bot.formatear_intervalo(90), "90 segundos")

    def test_formatear_ordenes_difusion_no_incluye_fecha_ni_lineas_vacias(self):
        batallas = [
            {"rival_id": 10},
            {"rival_id": 64},
            {"rival_id": 11},
        ]
        visuales = iter(
            [
                {"objetivo": "GANAR", "puntos_pais": 139, "puntos_rival": 5},
                {"objetivo": "PERDER", "puntos_pais": 62, "puntos_rival": 118},
                {"objetivo": None, "puntos_pais": 0, "puntos_rival": 0},
            ]
        )

        with patch.object(bot, "datos_visuales_batalla", side_effect=visuales):
            texto = bot.formatear_ordenes_difusion(batallas, {})

        self.assertEqual(texto, "ORDENES\n🇨🇱 Chile — SE PIERDE\n🇮🇹 Italy — SE GANA")

    def test_formatear_ordenes_difusion_compacta_sin_omitir_por_objetivo(self):
        for cantidad in (14, 15):
            with self.subTest(cantidad=cantidad):
                batallas = [{"rival_id": 64}] * cantidad
                with patch.object(bot, "datos_visuales_batalla", return_value={"objetivo": "PERDER"}):
                    texto = bot.formatear_ordenes_difusion(batallas, {})

                self.assertEqual(texto.splitlines(), ["🇨🇱 Chile: SE PIERDE"] * cantidad)
                self.assertEqual(len(texto) <= 280, cantidad == 14)

    def test_formatear_ordenes_difusion_recorta_solo_ordenes_completas(self):
        batallas = [{"rival_id": 64}] * 30
        with patch.object(bot, "datos_visuales_batalla", return_value={"objetivo": "PERDER"}):
            texto = bot.formatear_ordenes_difusion(batallas, {})

        lineas = texto.splitlines()
        self.assertLessEqual(len(texto), 500)
        self.assertTrue(lineas[:-1])
        self.assertEqual(set(lineas[:-1]), {"🇨🇱 Chile: SE PIERDE"})
        self.assertEqual(lineas[-1], f"... (+{30 - len(lineas[:-1])} ordenes)")

    def test_priority_keeps_actual_objective_first_without_duplication(self):
        batallas = [
            {"battle_id": 123457, "rival_id": 10}, {"battle_id": 123456, "rival_id": 64}, {"battle_id": 123458, "rival_id": 11},
        ]
        with patch.object(bot, "datos_visuales_batalla", side_effect=[
            {"objetivo": "PERDER"}, {"objetivo": "GANAR"}, {"objetivo": None},
        ]):
            texto = bot.formatear_ordenes_difusion(batallas, {}, batalla_prioritaria=123456)
        self.assertEqual(texto, "ORDENES\n\n⚠️ PRIO: 🇨🇱 CHILE - SE GANA ⚠️\n\n🇮🇹 Italy — SE PIERDE")

    def test_priority_not_shown_when_no_order(self):
        with patch.object(bot, "datos_visuales_batalla", return_value={"objetivo": None}):
            texto = bot.formatear_ordenes_difusion([{"battle_id": 123456, "rival_id": 64}], {}, batalla_prioritaria=123456)
        self.assertEqual(texto, "ORDENES\nNo hay órdenes activas.")

    def test_priority_survives_compaction_and_truncation(self):
        batallas = [{"battle_id": 123457, "rival_id": 10}] * 40 + [{"battle_id": 123456, "rival_id": 64}]
        with patch.object(bot, "datos_visuales_batalla", return_value={"objetivo": "GANAR"}):
            texto = bot.formatear_ordenes_difusion(batallas, {}, batalla_prioritaria=123456)
        self.assertLessEqual(len(texto), 500)
        self.assertTrue(texto.startswith("⚠️ PRIO: 🇨🇱 CHILE: SE GANA ⚠️\n\n"))
        self.assertEqual(texto.count("CHILE"), 1)

    def test_priority_blank_lines_match_sample(self):
        rivales = ["Finland", "Egypt", "Greece", "France", "Indonesia",
                   "Netherlands", "Uruguay", "Brazil", "Chile", "Nigeria", "Italy"]
        batallas = [{"battle_id": bot.buscar_country_id(pais) + 100000, "rival_id": bot.buscar_country_id(pais)} for pais in rivales]
        visuales = [{"objetivo": "PERDER"}] * 6 + [{"objetivo": "GANAR"}] * 5
        with patch.object(bot, "datos_visuales_batalla", side_effect=visuales):
            texto = bot.formatear_ordenes_difusion(batallas, {}, batalla_prioritaria=100010)
        self.assertEqual(texto, "ORDENES\n\n⚠️ PRIO: 🇮🇹 ITALY - SE GANA ⚠️\n\n🇫🇮 Finland — SE PIERDE\n🇪🇬 Egypt — SE PIERDE\n🇬🇷 Greece — SE PIERDE\n🇫🇷 France — SE PIERDE\n🇮🇩 Indonesia — SE PIERDE\n🇳🇱 Netherlands — SE PIERDE\n🇺🇾 Uruguay — SE GANA\n🇧🇷 Brazil — SE GANA\n🇨🇱 Chile — SE GANA\n🇳🇬 Nigeria — SE GANA")
        self.assertLessEqual(len(texto), 280)

    def test_priority_alone_has_no_trailing_blank(self):
        with patch.object(bot, "datos_visuales_batalla", return_value={"objetivo": "GANAR"}):
            texto = bot.formatear_ordenes_difusion([{"battle_id": 123456, "rival_id": 64}], {}, batalla_prioritaria=123456)
        self.assertEqual(texto, "ORDENES\n\n⚠️ PRIO: 🇨🇱 CHILE - SE GANA ⚠️")

    def test_priority_reads_persistent_country_setting(self):
        with patch.object(bot, "obtener_setting", side_effect=["123456", "", None, "bad", "-1"]) as read:
            self.assertEqual(bot.obtener_prioridad_difusion(2), 123456)
            for _ in range(4):
                self.assertIsNone(bot.obtener_prioridad_difusion(2))
            read.assert_called_with(2, "difusion_priority_battle")

    def test_priority_does_not_transfer_to_replacement_battle_of_same_country(self):
        original = {"battle_id": 123456, "rival_id": 64}
        replacement = {"battle_id": 123457, "rival_id": 64}
        with patch.object(bot, "datos_visuales_batalla", return_value={"objetivo": "GANAR"}):
            both = bot.formatear_ordenes_difusion([replacement, original], {}, batalla_prioritaria=123456)
            later = bot.formatear_ordenes_difusion([replacement], {}, batalla_prioritaria=123456)
        self.assertEqual(both, "ORDENES\n\n⚠️ PRIO: 🇨🇱 CHILE - SE GANA ⚠️\n\n🇨🇱 Chile — SE GANA")
        self.assertEqual(later, "ORDENES\n🇨🇱 Chile — SE GANA")

    def test_legacy_country_priority_is_not_reused(self):
        settings = {"difusion_priority_country": "64"}
        with patch.object(bot, "obtener_setting", side_effect=lambda monitor, key: settings.get(key)):
            self.assertIsNone(bot.obtener_prioridad_difusion(2))

    def test_formatear_ordenes_difusion_sin_ordenes(self):
        self.assertEqual(
            bot.formatear_ordenes_difusion([], {}),
            "ORDENES\nNo hay órdenes activas.",
        )

    def test_formatear_reporte_monitor_agrupa_perder_ganar_y_sin_orden(self):
        batallas = [
            {"battle_id": 1},
            {"battle_id": 2},
            {"battle_id": 3},
        ]
        objetivos = {
            1: {"objetivo": None},
            2: {"objetivo": "GANAR"},
            3: {"objetivo": "PERDER"},
        }

        with patch.object(
            bot,
            "datos_visuales_batalla",
            side_effect=lambda item, *_args: objetivos[item["battle_id"]],
        ), patch.object(
            bot,
            "formatear_batalla_pais",
            side_effect=lambda item, *_args: f"B{item['battle_id']}",
        ):
            reporte = bot.formatear_reporte_monitor(
                {"name": "Argentina"},
                batallas,
                {},
            )

        self.assertIn("Batallas activas: 3", reporte)
        self.assertLess(reporte.index("B3"), reporte.index("B2"))
        self.assertLess(reporte.index("B2"), reporte.index("B1"))

    def test_resolver_monitor_por_texto_matches_known_forms(self):
        fake_monitor = {
            "id": 7,
            "erepublik_country_id": 27,
            "name": "Argentina",
            "telegram_command": "argentina",
        }
        with patch.object(
            bot,
            "obtener_monitor_por_id",
            side_effect=lambda value: fake_monitor if int(value) == 7 else None,
        ), patch.object(
            bot,
            "obtener_monitor_por_country_id",
            side_effect=lambda value: fake_monitor if int(value) == 27 else None,
        ), patch.object(
            bot,
            "obtener_monitor_por_alias",
            side_effect=lambda value: fake_monitor if str(value).lower() == "argentina" else None,
        ), patch.object(
            bot,
            "buscar_country_id",
            return_value=27,
        ):
            self.assertEqual(bot.resolver_monitor_por_texto("7"), fake_monitor)
            self.assertEqual(bot.resolver_monitor_por_texto("27"), fake_monitor)
            self.assertEqual(bot.resolver_monitor_por_texto("Argentina"), fake_monitor)
            self.assertEqual(bot.resolver_monitor_por_texto("argentina"), fake_monitor)

    def test_resolver_pais_orden_accepts_name_and_known_id(self):
        self.assertEqual(bot.resolver_pais_orden("Chile"), 64)
        self.assertEqual(bot.resolver_pais_orden("64"), 64)
        self.assertIsNone(bot.resolver_pais_orden("999999"))

    def test_normalizar_regla_orden_accepts_common_variants(self):
        self.assertEqual(bot.normalizar_regla_orden("defensor"), "DEFENSOR")
        self.assertEqual(bot.normalizar_regla_orden("def"), "DEFENSOR")
        self.assertEqual(bot.normalizar_regla_orden("attacker"), "ATACANTE")
        self.assertEqual(bot.normalizar_regla_orden("ataque"), "ATACANTE")
        self.assertIsNone(bot.normalizar_regla_orden("neutral"))

    def test_orden_unica_tiene_prioridad_sobre_orden_general(self):
        item = {
            "battle_id": 123456,
            "rival_id": 64,
            "country_id": 27,
            "invader_id": 27,
            "defender_id": 64,
        }

        self.assertEqual(
            bot.obtener_objetivo_auto(
                item,
                {64: "DEFENSOR"},
                {123456: "ATACANTE"},
            ),
            "GANAR",
        )

    def test_obtener_batallas_vacias_filtra_division_y_antiguedad(self):
        data = {
            "time": 3600,
            "battles": {
                "101": {
                    "start": 0,
                    "inv": {"id": 27, "points": 0},
                    "def": {"id": 64, "points": 0},
                    "div": {
                        "1": {"div": 3, "wall": {"for": 27, "dom": 50}},
                    },
                },
                "102": {
                    "start": 3500,
                    "inv": {"id": 27, "points": 0},
                    "def": {"id": 65, "points": 0},
                    "div": {
                        "1": {"div": 3, "wall": {"for": 27, "dom": 50}},
                    },
                },
                "103": {
                    "start": 0,
                    "inv": {"id": 27, "points": 0},
                    "def": {"id": 66, "points": 0},
                    "div": {
                        "1": {"div": 3, "wall": {"for": 27, "dom": 60}},
                    },
                },
                "104": {
                    "start": 0,
                    "inv": {"id": 27, "points": 0},
                    "def": {"id": 67, "points": 0},
                    "div": {
                        "1": {"div": 3, "wall": {"for": 27, "dom": 100}},
                    },
                },
            },
        }

        resultado = bot.obtener_batallas_vacias(data, 3, 50)

        self.assertEqual([item["battle_id"] for item in resultado], [101, 104])
        self.assertEqual(bot.resolver_division("aire"), 11)
        self.assertEqual(bot.formatear_antiguedad(3660), "1 h 1 min")
        self.assertTrue(
            bot.division_tiene_lado_sin_dominio({"percentage": 100})
        )
        self.assertFalse(
            bot.division_tiene_lado_sin_dominio({"percentage": 60})
        )

    def test_obtener_minuto_batalla_usa_hora_del_servidor(self):
        item = {
            "batalla": {"start": 0},
            "server_time": 3600,
        }

        self.assertEqual(bot.obtener_minuto_batalla(item), 60)

    def test_indicadores_solo_muestran_rojo_si_el_resultado_es_incorrecto(self):
        self.assertEqual(bot.indicador_score(60, 40, "GANAR"), "")
        self.assertEqual(bot.indicador_score(40, 60, "GANAR"), "🔴")
        self.assertEqual(bot.indicador_score(40, 60, "PERDER"), "")
        self.assertEqual(bot.indicador_score(60, 40, "PERDER"), "🔴")
        self.assertEqual(bot.indicador_division(60, 40, "GANAR", True), "")
        self.assertEqual(bot.indicador_division(40, 60, "GANAR", True), "⚠️")

    def test_alerta_de_score_general_usa_el_puntaje_del_lado_incorrecto(self):
        self.assertTrue(bot.alerta_score_general_alcanzada(40, 50, "GANAR"))
        self.assertFalse(bot.alerta_score_general_alcanzada(40, 49, "GANAR"))
        self.assertTrue(bot.alerta_score_general_alcanzada(50, 40, "PERDER"))
        self.assertFalse(bot.alerta_score_general_alcanzada(40, 50, "PERDER"))
        self.assertFalse(bot.alerta_score_general_alcanzada(60, 40, "GANAR"))

    def test_umbral_score_general_devuelve_el_mayor_escalon_alcanzado(self):
        self.assertEqual(bot.obtener_umbral_score_general(40, 50, "GANAR"), 50)
        self.assertEqual(bot.obtener_umbral_score_general(40, 110, "GANAR"), 100)
        self.assertEqual(bot.obtener_umbral_score_general(40, 135, "GANAR"), 130)
        self.assertEqual(bot.obtener_umbral_score_general(50, 40, "PERDER"), 50)
        self.assertIsNone(bot.obtener_umbral_score_general(60, 40, "GANAR"))

    def test_monitor_no_alerta_divisiones_si_el_tanteador_general_es_correcto(self):
        item = {"battle_id": 1, "rival_id": 64}
        visual = {
            "objetivo": "GANAR",
            "puntos_pais": 70,
            "puntos_rival": 30,
            "indicador_score": "",
            "divisiones": {
                3: {
                    "pais": 40,
                    "rival": 60,
                    "indicador": "⚠️",
                }
            },
        }
        with patch.object(bot, "datos_visuales_batalla", return_value=visual):
            evaluacion = bot.evaluar_batalla_para_alerta(item, {})

        self.assertEqual(evaluacion["signature"], "OK")
        self.assertEqual(evaluacion["problemas"], [])

    def test_formatear_bloques_eventos_groups_by_type(self):
        monitor = {"name": "Argentina"}
        eventos = [
            {
                "tipo": "alerta",
                "rival_id": 64,
                "battle_id": 1,
                "objetivo": "GANAR",
                "problemas": ["T"],
                "resumen": "T 1-0",
            },
            {
                "tipo": "recuperado",
                "rival_id": 65,
                "battle_id": 2,
                "objetivo": "PERDER",
                "problemas": [],
                "resumen": "T 0-1",
            },
        ]

        bloques = bot.formatear_bloques_eventos(monitor, eventos)

        self.assertEqual(len(bloques), 2)
        self.assertIn("🚨 ALERTAS - Argentina", bloques[0])
        self.assertIn("✅ RECUPERACIONES - Argentina", bloques[1])

    def test_procesar_estados_alerta_no_repite_misma_senal(self):
        class FakeCursor:
            def __init__(self):
                self.executed = []

            def execute(self, query, params=None):
                self.executed.append((query.strip(), params))

            def fetchall(self):
                return [(101, "T", True)]

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        class FakeConn:
            def __init__(self):
                self.cursor_obj = FakeCursor()

            def cursor(self):
                return self.cursor_obj

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        fake_conn = FakeConn()

        with patch.object(bot, "conectar_db", return_value=fake_conn):
            eventos = bot.procesar_estados_alerta(
                1,
                [
                    {
                        "battle_id": 101,
                        "rival_id": 64,
                        "objetivo": "GANAR",
                        "problemas": ["T"],
                        "signature": "T",
                        "umbral_score": None,
                        "resumen": "T 1-0",
                    }
                ],
            )

        self.assertEqual(eventos, [])
        self.assertGreaterEqual(len(fake_conn.cursor_obj.executed), 2)

    def test_procesar_estados_alerta_notifica_recuperacion(self):
        class FakeCursor:
            def __init__(self):
                self.executed = []

            def execute(self, query, params=None):
                self.executed.append((query.strip(), params))

            def fetchall(self):
                return [(202, "T", True)]

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        class FakeConn:
            def __init__(self):
                self.cursor_obj = FakeCursor()

            def cursor(self):
                return self.cursor_obj

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        fake_conn = FakeConn()

        with patch.object(bot, "conectar_db", return_value=fake_conn):
            eventos = bot.procesar_estados_alerta(
                1,
                [
                    {
                        "battle_id": 202,
                        "rival_id": 64,
                        "objetivo": "GANAR",
                        "problemas": [],
                        "signature": "OK",
                        "umbral_score": None,
                        "resumen": "T 1-0",
                    }
                ],
            )

        self.assertEqual(eventos, [])


class PaisHandlersTest(unittest.IsolatedAsyncioTestCase):
    async def test_help_muestra_comandos_publicos_y_configuracion_de_ordenes(self):
        update = types.SimpleNamespace(
            message=types.SimpleNamespace(reply_text=AsyncMock()),
        )

        update.effective_chat = types.SimpleNamespace(type="private")
        with patch.object(bot, "es_admin", return_value=True):
            await bot.help_command(update, types.SimpleNamespace())

        mensaje = update.message.reply_text.await_args.args[0]
        self.assertIn("/ordenes", mensaje)
        self.assertIn("/orden &lt;país o ID&gt; defensor|atacante", mensaje)
        self.assertIn("/sinorden &lt;país o ID&gt;", mensaje)
        self.assertIn("/ordenunica &lt;ID de batalla&gt; defensor|atacante", mensaje)
        self.assertIn("/sinordenunica &lt;ID de batalla&gt;", mensaje)
        self.assertIn("solo el dueño", mensaje)
        self.assertIn("La orden única no modifica la orden permanente", mensaje)
        self.assertIn("/batallas", mensaje)
        self.assertIn("50 puntos", mensaje)
        self.assertIn("100 y 130 puntos", mensaje)
        self.assertIn("chequeo automático", mensaje)
        self.assertIn("🔴 junto a T", mensaje)
        self.assertIn("⚠️ junto a D3", mensaje)
        self.assertIn("/alertas revocar", mensaje)
        self.assertIn("/vacias", mensaje)
        self.assertIn("/intervalo", mensaje)

    async def test_autorizar_guarda_usuario_para_el_pais_actual(self):
        update = types.SimpleNamespace(
            effective_user=types.SimpleNamespace(id=10),
            effective_chat=types.SimpleNamespace(id=123),
            message=types.SimpleNamespace(reply_text=AsyncMock()),
        )
        context = types.SimpleNamespace(args=["456", "@nuevo_usuario"])
        monitor = {"id": 7, "name": "Argentina"}

        with patch.object(bot, "resolver_monitor_contexto", return_value=monitor), patch.object(
            bot, "es_admin", return_value=True
        ), patch.object(bot, "guardar_admin") as guardar:
            await bot.autorizar(update, context)

        guardar.assert_called_once_with(7, 456, "@nuevo_usuario")
        update.message.reply_text.assert_awaited_once()

    async def test_autorizar_puede_usar_el_mensaje_al_que_se_respondio(self):
        update = types.SimpleNamespace(
            effective_user=types.SimpleNamespace(id=10),
            effective_chat=types.SimpleNamespace(id=123),
            message=types.SimpleNamespace(
                reply_to_message=types.SimpleNamespace(
                    from_user=types.SimpleNamespace(id=456, username="nuevo")
                ),
                reply_text=AsyncMock(),
            ),
        )
        context = types.SimpleNamespace(args=[])
        monitor = {"id": 7, "name": "Argentina"}

        with patch.object(bot, "resolver_monitor_contexto", return_value=monitor), patch.object(
            bot, "es_admin", return_value=True
        ), patch.object(bot, "guardar_admin") as guardar:
            await bot.autorizar(update, context)

        guardar.assert_called_once_with(7, 456, "@nuevo")

    async def test_paises_with_argument_sets_chat_country(self):
        fake_monitor = {
            "id": 7,
            "erepublik_country_id": 27,
            "name": "Argentina",
            "telegram_command": "argentina",
        }

        update = types.SimpleNamespace(
            effective_chat=types.SimpleNamespace(id=123),
            message=types.SimpleNamespace(reply_text=AsyncMock()),
        )
        context = types.SimpleNamespace(args=["Argentina"])

        with patch.object(bot, "resolver_monitor_por_texto", return_value=fake_monitor), patch.object(
            bot,
            "guardar_preferencia_chat",
            return_value=None,
        ) as guardar_preferencia_chat:
            await bot.paises(update, context)

        guardar_preferencia_chat.assert_called_once_with(123, 7)
        update.message.reply_text.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
