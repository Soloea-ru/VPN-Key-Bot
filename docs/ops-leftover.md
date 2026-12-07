# Операционные хвосты (не этот PR)

Живой VPS и BotFather этим PR не трогаем. Сделать вручную до первого чужого пользователя:

1. UFW / security group: WAN только SSH с IP админа и UDP 39743. Закрыть 5432, 8000, 3X-UI, неиспользуемый Docker-publish. То же для IPv6.
2. BotFather: `/setjoingroups` off. Menu Button → HTTPS `APP_URL`.
3. Скопировать `scripts/awg-peer.sh` на хост (`root:root` `0755`) и sudoers из `scripts/sudoers.bot-awg`.
4. Drop-in обфускации (`AWG_OBFUSCATION_FILE`) с живыми `I1` и `HeaderProtectionKey`, без `PrivateKey`.
5. Если старый Compose с `vpn_pass` / `:5432` / `:8000` когда-либо был в проде — сменить пароли Postgres и 3X-UI и отозвать VLESS UUID.
6. Проверить туннель с сотовой сети.

Админский статус сервера в боте — «интерфейс / число пиров / handshake», не сырой `awg show` и никогда `showconf`.
Сэмплы трафика пишет backend-collector; дашборд — `GET /api/admin/traffic` после HMAC.
