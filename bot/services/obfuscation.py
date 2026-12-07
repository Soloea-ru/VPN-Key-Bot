"""Обфускация клиента AmneziaWG 3.1. Значения Jc/S/H — с живого `awg show` или дефолты инвентаря.

I1 и HeaderProtectionKey не хардкодим: только drop-in файл без PrivateKey.
Пустые I2–I5 никогда не эмитим.
"""

from __future__ import annotations

import re
from pathlib import Path

from bot.config import AppConfig

DEFAULT_OBFUSCATION: dict[str, str] = {
    "Jc": "3",
    "Jmin": "50",
    "Jmax": "135",
    "S1": "113",
    "S2": "62",
    "S3": "29",
    "S4": "18",
    "H1": "1",
    "H2": "2",
    "H3": "3",
    "H4": "4",
    "ContentPaddingAddition": "32-128",
}

EMIT_ORDER = (
    "Jc",
    "Jmin",
    "Jmax",
    "S1",
    "S2",
    "S3",
    "S4",
    "H1",
    "H2",
    "H3",
    "H4",
    "I1",
    "HeaderProtectionKey",
    "ContentPaddingAddition",
)

SKIP_ALWAYS = frozenset({"I2", "I3", "I4", "I5", "PrivateKey", "Address", "DNS", "MTU"})

_SHOW_KV = re.compile(
    r"^\s*(jc|jmin|jmax|s[1-4]|h[1-4]|contentpaddingaddition)\s*:\s*(\S+)",
    re.IGNORECASE,
)
_SHOW_PUB = re.compile(r"^\s*public key:\s*(\S+)", re.IGNORECASE)
_FILE_KV = re.compile(r"^([A-Za-z][A-Za-z0-9]*)\s*=\s*(.*)$")


def _canonical_key(raw: str) -> str:
    mapping = {
        "jc": "Jc",
        "jmin": "Jmin",
        "jmax": "Jmax",
        "s1": "S1",
        "s2": "S2",
        "s3": "S3",
        "s4": "S4",
        "h1": "H1",
        "h2": "H2",
        "h3": "H3",
        "h4": "H4",
        "i1": "I1",
        "headerprotectionkey": "HeaderProtectionKey",
        "contentpaddingaddition": "ContentPaddingAddition",
    }
    return mapping.get(raw.lower(), raw)


def parse_show_obfuscation(stdout: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for line in (stdout or "").splitlines():
        match = _SHOW_KV.match(line)
        if match:
            found[_canonical_key(match.group(1))] = match.group(2).strip()
    return found


def parse_server_public_key(stdout: str) -> str:
    for line in (stdout or "").splitlines():
        match = _SHOW_PUB.match(line)
        if match:
            return match.group(1).strip()
    return ""


def parse_obfuscation_file(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("["):
            continue
        match = _FILE_KV.match(line)
        if not match:
            continue
        key = _canonical_key(match.group(1))
        value = match.group(2).strip()
        if key in SKIP_ALWAYS:
            continue
        if not value:
            continue
        found[key] = value
    return found


def load_obfuscation_file(path: str) -> dict[str, str]:
    if not path:
        return {}
    file_path = Path(path)
    if not file_path.is_file():
        return {}
    try:
        return parse_obfuscation_file(file_path.read_text(encoding="utf-8"))
    except OSError:
        return {}


def merge_obfuscation(
    show_stdout: str = "",
    file_values: dict[str, str] | None = None,
) -> dict[str, str]:
    merged = dict(DEFAULT_OBFUSCATION)
    merged.update(parse_show_obfuscation(show_stdout))
    merged.update(file_values or {})
    return merged


def obfuscation_lines(values: dict[str, str]) -> list[str]:
    lines: list[str] = []
    for key in EMIT_ORDER:
        value = (values.get(key) or "").strip()
        if not value:
            continue
        lines.append(f"{key} = {value}")
    return lines


def extra_interface_lines(config: AppConfig, show_stdout: str = "") -> list[str]:
    file_values = load_obfuscation_file(config.awg_obfuscation_file)
    return obfuscation_lines(merge_obfuscation(show_stdout, file_values))
