from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot.services.traffic import delta_bytes, parse_handshakes, parse_transfer


class TrafficParseTests(unittest.TestCase):
    def test_parse_transfer_and_handshakes(self) -> None:
        pub = "A" * 43 + "="
        transfer = f"{pub}\t100\t20\nnot-a-key 1 2\n"
        rows = parse_transfer(transfer)
        self.assertEqual(rows, [(pub, 100, 20)])
        hands = parse_handshakes(f"{pub}\t1700000000\n")
        self.assertEqual(hands[pub], 1700000000)

    def test_delta_zero_on_reset(self) -> None:
        self.assertEqual(delta_bytes(None, 50), 0)
        self.assertEqual(delta_bytes(10, 40), 30)
        self.assertEqual(delta_bytes(90, 5), 0)


if __name__ == "__main__":
    unittest.main()
