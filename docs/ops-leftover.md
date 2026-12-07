# Операционные хвосты (не git)

Файлы стека (Compose, Caddy, systemd, sudoers) уже в репозитории. На живом VPS сделать вручную:

1. DNS A-запись `APP_HOST` на `80.71.236.36`. Let's Encrypt не выдаст сертификат на голый IP.
2. 443: если MTProxy держит порт — не снимать самовольно. Нужен отдельный hostname + Caddy/Tunnel или SNI.
3. `cp .env.example .env` и заполнить секреты. `sudo ./deploy/install-wrapper.sh` (это **не** bootstrap-awg.sh).
4. Drop-in обфускации (`AWG_OBFUSCATION_FILE`) с живыми `I1` и `HeaderProtectionKey`, без `PrivateKey`.
5. `systemctl enable --now docker awg-peer-proxy vpn-key-bot`; `systemctl enable awg-quick@awg0`.
6. BotFather: Menu Button на `https://<APP_HOST>/`, `/setjoingroups` off.
7. UFW: WAN — SSH админа, UDP 39743, TCP 80/443. Закрыть 5432, 8000, 3X-UI. То же для IPv6.
8. Проверка после reboot: `docker compose ps` без ручного `up`; `awg-quick@awg0` active.
9. Если старый Compose с `vpn_pass` / `:5432` / `:8000` когда-либо был в проде — сменить пароли и отозвать VLESS UUID.

Админский статус — «интерфейс / число пиров / handshake», не сырой `awg show` и никогда `showconf`.
Сэмплы трафика пишет backend-collector; дашборд — `GET /api/admin/traffic` после HMAC.
