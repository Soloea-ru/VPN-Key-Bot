#!/bin/bash
# Ставит хостовую обёртку awg, sudoers и прокси-сокет.
# Не трогает живой awg0 и не запускает bootstrap-awg.sh.
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "нужен root" >&2
  exit 1
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# Живой awg0 не пересоздаём. bootstrap-awg.sh никогда не вызываем.

if ! getent group bot >/dev/null 2>&1; then
  groupadd --system --gid 10001 bot
fi

if ! id -u bot >/dev/null 2>&1; then
  useradd --system --uid 10001 --gid bot --home-dir /nonexistent \
    --shell /usr/sbin/nologin bot
fi

install -m 0755 -o root -g root "${ROOT}/scripts/awg-peer.sh" /usr/local/bin/awg-peer.sh
install -m 0755 -o root -g root "${ROOT}/scripts/awg-peer-proxy.py" /usr/local/bin/awg-peer-proxy.py

visudo -c -f "${ROOT}/scripts/sudoers.bot-awg"
install -m 0440 -o root -g root "${ROOT}/scripts/sudoers.bot-awg" /etc/sudoers.d/bot-awg
visudo -c

tmp="$(mktemp)"
sed "s|/opt/vpn-key-bot/scripts/awg-peer-proxy.py|/usr/local/bin/awg-peer-proxy.py|" \
  "${ROOT}/deploy/awg-peer-proxy.service" >"${tmp}"
install -m 0644 -o root -g root "${tmp}" /etc/systemd/system/awg-peer-proxy.service
rm -f "${tmp}"

tmp="$(mktemp)"
sed "s|WorkingDirectory=/opt/vpn-key-bot|WorkingDirectory=${ROOT}|" \
  "${ROOT}/deploy/vpn-key-bot.service" >"${tmp}"
install -m 0644 -o root -g root "${tmp}" /etc/systemd/system/vpn-key-bot.service
rm -f "${tmp}"

systemctl daemon-reload
systemctl enable docker.service
systemctl enable awg-quick@awg0.service
systemctl enable awg-peer-proxy.service
systemctl enable vpn-key-bot.service

echo "обёртка, sudoers и unit-ы установлены; awg0 не пересоздавался"
echo "дальше: заполнить ${ROOT}/.env и systemctl start awg-peer-proxy vpn-key-bot"
