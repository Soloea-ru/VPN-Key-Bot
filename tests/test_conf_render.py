from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot.config import load_config, reset_config
from bot.services.conf import render_client_conf
from bot.services.obfuscation import extra_interface_lines, merge_obfuscation, obfuscation_lines


class ConfRenderTests(unittest.TestCase):
    def setUp(self) -> None:
        os.environ.update(
            {
                "BOT_TOKEN": "t",
                "ADMIN_TELEGRAM_ID": "42",
                "DATABASE_URL": "postgresql+asyncpg://u:p@localhost/db",
                "AWG_ENDPOINT": "80.71.236.36:39743",
                "AWG_SERVER_PUBLIC_KEY": "TzjhCEv6/J5w2E6VLO34CgeFvwT8JiAYvJPjOvTrSh4=",
            }
        )
        reset_config()
        self.config = load_config()

    def test_compact_31_no_empty_i_lines(self) -> None:
        extras = obfuscation_lines(
            merge_obfuscation(
                "  jc: 3\n  jmin: 50\n",
                {"I1": "camouflage", "I2": "", "HeaderProtectionKey": "hdrkey"},
            )
        )
        conf = render_client_conf(
            config=self.config,
            private_key="client-priv",
            address="10.9.9.7",
            psk="psk-value",
            extra_interface_lines=extras,
        )
        self.assertIn("Jc = 3", conf)
        self.assertIn("I1 = camouflage", conf)
        self.assertIn("HeaderProtectionKey = hdrkey", conf)
        self.assertNotIn("I2", conf)
        self.assertNotIn("I3", conf)
        self.assertNotIn("I4", conf)
        self.assertNotIn("I5", conf)
        self.assertIn("PresharedKey = psk-value", conf)
        self.assertIn("Endpoint = 80.71.236.36:39743", conf)
        self.assertIn("AllowedIPs = 0.0.0.0/0", conf)
        self.assertNotIn("::/0", conf)

    def test_omits_empty_psk(self) -> None:
        conf = render_client_conf(
            config=self.config,
            private_key="k",
            address="10.9.9.8",
            psk="",
            extra_interface_lines=extra_interface_lines(self.config, ""),
        )
        self.assertNotIn("PresharedKey", conf)
        self.assertIn("Jc = 3", conf)


if __name__ == "__main__":
    unittest.main()
