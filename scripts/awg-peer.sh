#!/bin/bash
# Обёртка dataplane AmneziaWG. Только argv, без shell из Telegram.
# Разрешены: add | remove | save | show | show-transfer | show-handshakes | genkey | pubkey | genpsk
# Запрещён showconf (там PrivateKey сервера).
set -euo pipefail

umask 077

IFACE="${AWG_INTERFACE:-awg0}"
if [[ ! "$IFACE" =~ ^[A-Za-z0-9]+$ ]]; then
  echo "invalid interface" >&2
  exit 2
fi

pubkey_ok() {
  [[ "$1" =~ ^[A-Za-z0-9+/]{42,44}=$ ]]
}

# Клиентские IP: 10.9.9.7–254. .1 сервер, .2–.6 installer.
ip_ok() {
  local ip="$1"
  local n
  [[ "$ip" =~ ^10\.9\.9\.([0-9]{1,3})$ ]] || return 1
  n="${BASH_REMATCH[1]}"
  if ((10#$n < 7 || 10#$n > 254)); then
    return 1
  fi
  return 0
}

cmd="${1:-}"
if [[ "$#" -gt 0 ]]; then
  shift
fi

case "$cmd" in
  add)
    pubkey="${1:-}"
    ip="${2:-}"
    if ! pubkey_ok "$pubkey"; then
      echo "invalid pubkey" >&2
      exit 2
    fi
    if ! ip_ok "$ip"; then
      echo "invalid ip" >&2
      exit 2
    fi
    psk_file="$(mktemp)"
    trap 'rm -f -- "$psk_file"' EXIT
    cat >"$psk_file"
    chmod 600 "$psk_file"
    awg set "$IFACE" peer "$pubkey" preshared-key "$psk_file" allowed-ips "${ip}/32"
    ;;
  remove)
    pubkey="${1:-}"
    if ! pubkey_ok "$pubkey"; then
      echo "invalid pubkey" >&2
      exit 2
    fi
    awg set "$IFACE" peer "$pubkey" remove
    ;;
  save)
    awg-quick save "$IFACE"
    ;;
  show)
    awg show "$IFACE"
    ;;
  show-transfer)
    awg show "$IFACE" transfer
    ;;
  show-handshakes)
    awg show "$IFACE" latest-handshakes
    ;;
  genkey)
    awg genkey
    ;;
  pubkey)
    awg pubkey
    ;;
  genpsk)
    awg genpsk
    ;;
  showconf|*)
    echo "unsupported command" >&2
    exit 2
    ;;
esac
