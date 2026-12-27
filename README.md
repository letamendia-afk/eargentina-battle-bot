# eRepublik Country Monitor

Bot de Telegram para monitoreo de campañas de eRepublik.

El proyecto nació para Argentina, pero la lógica y la base están preparadas para configurar otros países sin duplicar el bot.

## Funciones actuales

- Lista batallas activas del país monitoreado.
- Muestra tanteador total y situación de D3, D4 y Air.
- Permite cargar órdenes por rival: debe ganar el defensor o el atacante.
- Deduce automáticamente si el país monitoreado debe GANAR o PERDER.
- Guarda órdenes y administradores en PostgreSQL.
- Monitor automático de campañas con órdenes activas.
- Alertas solo cuando cambia la situación, evitando mensajes repetidos cada ciclo.
- Estado de alertas persistente entre reinicios.

## Comandos

La guía para usuarios comunes está en [`docs/GUIA_USUARIOS.md`](docs/GUIA_USUARIOS.md).

- `/batallas` — lista batallas activas.
- `/ayuda` o `/help` — muestra los comandos disponibles para usuarios generales.
- `/vacias <D3|D4|A> <minutos>` — lista, entre todos los países, rondas con pared `50%-50%`, `100%-0%` o `0%-100%` que superan la antigüedad indicada.
- `/pais <país>` — fija el país monitoreado para este chat. `/pais reset` vuelve al país por defecto.
- `/paises` — lista los países activos configurados en la base. Con argumento, también fija el país del chat.
- `/<alias_pais>` — alias configurado en `monitored_countries.telegram_command`.
- `/orden <pais o ID> defensor|atacante` — crea o actualiza una orden persistente. Solo administradores.
- `/sinorden <pais o ID>` — desactiva una orden. Solo administradores.
- `/ordenunica <ID de batalla> defensor|atacante` — aplica una orden solo a una batalla activa. Solo administradores.
- `/sinordenunica <ID de batalla>` — elimina una orden excepcional. Solo administradores.
- `/ordenes` — lista órdenes activas.
- `/difundir` — genera un texto compacto (objetivo: 280 caracteres; máximo: 500) para compartir en WhatsApp o el juego. Incluye bandera, rival y orden efectiva como `SE GANA` o `SE PIERDE`, sin fecha ni hora.

Las órdenes quedan guardadas por rival en PostgreSQL. Por ejemplo, `/orden 64 defensor` mantiene como objetivo que el defensor gane cada vez que aparezca ese rival, hasta usar `/sinorden 64` o reemplazarla con otra orden.
- `/monitor` — muestra estado del monitor automático.
- `/alertas on|off` — activa o pausa alertas y, al activar, usa el chat actual como destino. Solo administradores.
- `/intervalo <segundos>` — cambia el intervalo de revisión (de 30 segundos a 1 hora). Solo administradores.
- `/chequear` — fuerza una revisión manual. Solo administradores.
- `/estado` — estado general del bot.
- `/id` — muestra User ID y Chat ID de Telegram.
- `/autorizar <User ID> [@usuario]` — habilita a un usuario específico como administrador del país actual. Solo administradores.
- `/desautorizar <User ID>` — quita ese permiso. Solo administradores.
- `/test` — batalla de control histórica si sigue disponible en campañas activas.

## Variables de entorno / GitHub Secrets

- `TELEGRAM_TOKEN` — token del bot de Telegram.
- `EREPUBLIK_COOKIE` — cookie de sesión usada para consultar eRepublik.
- `DATABASE_URL` — URI PostgreSQL estándar.
- `MONITORED_COUNTRY_ID` — opcional; por defecto `27` (Argentina).

No guardar valores reales de estos Secrets en el repositorio.

## Base de datos

El esquema está en [`schema.sql`](schema.sql).

Está escrito con PostgreSQL estándar para reducir dependencia de Supabase. La misma estructura puede migrarse a PostgreSQL en OCI u otro proveedor cambiando principalmente `DATABASE_URL`.

Tablas principales:

- `monitored_countries`
- `country_admins`
- `campaign_orders`
- `country_settings`
- `chat_country_preferences`
- `monitor_alert_state`

## Monitor automático

Por defecto revisa cada 5 minutos. El reporte periódico se envía al chat configurado y muestra las batallas activas. Las alertas especiales se emiten únicamente para campañas con una orden activa, cuando el lado equivocado cruza los umbrales de 50, 100 o 130 puntos en el tanteador general.

El monitor lee todos los países activos configurados en `monitored_countries` y respeta el intervalo y el chat de alertas de cada uno. Si en un chat querés trabajar con otro país, usá `/pais <país>` para fijar el contexto de ese chat.

Una alerta se genera cuando cambia el conjunto de elementos que están fuera del objetivo (tanteador total, D3, D4 o Air). Si la situación no cambia, no vuelve a enviar la misma alerta. Cuando todo vuelve a estar alineado, envía un aviso de recuperación.

## GitHub Actions

El workflow `eArgentina Battle Bot` se inicia manualmente o al publicar cambios relevantes en `main`. A las cinco horas desde que arranca su supervisor, solicita un reemplazo por `workflow_dispatch` con el token temporal de GitHub Actions. Conserva el proceso actual hasta que GitHub inicia el relevo; su grupo de concurrencia cancela la ejecución anterior para evitar dos instancias haciendo polling. Si falla la solicitud, reintenta al minuto mientras aún dispone de tiempo.

El workflow independiente `Bot watchdog` revisa cada media hora (minutos 17 y 47 UTC) si hay una ejecución activa o pendiente. Solo solicita un arranque cuando no encuentra ninguna y el workflow del bot está habilitado. GitHub puede demorar los horarios o el arranque del runner, por lo que no garantiza continuidad sin interrupciones. El watchdog no cancela una ejecución sana. Para detener el servicio deliberadamente, deshabilitá ambos workflows antes de cancelar el job activo; de otro modo, el watchdog puede recuperarlo.

## Portabilidad

Supabase se usa actualmente como PostgreSQL administrado. La lógica del bot no depende de la API específica de Supabase; se conecta mediante `psycopg` y una URI PostgreSQL estándar.

## Despliegue permanente

Si querés dejar el bot corriendo de forma continua sin depender de GitHub Actions como runtime, el camino recomendado es Oracle Cloud Always Free.

La guía corta está en [`deploy/oci/README.md`](deploy/oci/README.md). Ahí quedan separados:

- el servicio `systemd` para arrancar el bot al prender la VM;
- el archivo de variables de entorno con los secretos ya conocidos;
- y los pasos mínimos para instalarlo en una instancia Linux chica.

GitHub Actions puede quedarse como integración continua, pero la ejecución permanente conviene moverla a la VM de Oracle.
