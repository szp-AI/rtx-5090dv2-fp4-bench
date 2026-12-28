"""CPU dependence model and static image checks. No driver or compiler."""
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compile_steady import ROOT, ARMS, need, load_pairs


def model(early_bar, early_b, bar_at=29, load_at=None):
    # An ordinal is the zero-based index of the MMA just completed.
    # The two B pairs from the other warp row are 512 bytes apart.
    total = regular = 0
    for s in range(2048):
        change = 4 <= s < 2044 and s % 4 != 0
        regular += int(change)
        barrier = bar_at if change and early_bar else 34
        stores = (5, 12, 28 if s >= 4 and s % 4 == 0 else 25, 27)
        need(barrier >= max(stores), "store after barrier")
        for warp in range(8):
            row, col = divmod(warp, 4)
            peer = (1 - row) * 4 + col
            offsets = [10 + col * 4 + (1 - row) * 2 + j for j in (0, 1)]
            need(offsets == [10 + (peer % 4) * 4 + (peer // 4) * 2 + j
                             for j in (0, 1)], "peer B fragment")
            b = [s] * 8
            move = barrier if change and early_b else 39
            if change and load_at is not None:
                move = load_at
            for pp in range(40):
                need(b[pp // 5] == s, "B read after overwrite")
                total += 1
                if s == 2047:
                    continue
                if pp in (12, stores[2]):
                    k = 0 if pp == 12 else 2
                    b[k:k + 2] = [s + 1] * 2
                if pp == move:
                    need(move >= barrier, "B before barrier")
                    b[4:6] = [s + 1] * 2
                if pp == 39:
                    b[6:8] = [s + 1] * 2
            if s != 2047:
                need(b == [s + 1] * 8, "incomplete B set")
    return regular, total


class Checks(unittest.TestCase):
    def test_steps(self):
        for arm, pair in ARMS.items():
            with self.subTest(arm=arm):
                self.assertEqual(model(*pair), (1530, 655360))

    def test_late_store(self):
        with self.assertRaisesRegex(ValueError, "store after"):
            model(True, False, bar_at=26)

    def test_overwrite(self):
        with self.assertRaisesRegex(ValueError, "overwrite"):
            model(True, True, bar_at=28)

    def test_load_before_barrier(self):
        with self.assertRaisesRegex(ValueError, "before barrier"):
            model(False, True, load_at=29)

    def test_ambiguous_address(self):
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            load_pairs([(t, "BAR", "") for t in range(4)])

    def test_static_receipt(self):
        report = json.loads((ROOT / "build.json").read_bytes())
        self.assertIs(report["device_run"], False)
        images = report["images"]
        self.assertEqual(set(images), {k + x for k in ARMS for x in ("", "_check")})
        self.assertEqual(len({v["text_sha256"] for v in images.values()}), 8)
        for tag, data in images.items():
            self.assertEqual(data["counts"]["IMMA"], 480)
            self.assertEqual(len(data["barriers"]), 15)
            if tag in ARMS:
                self.assertEqual(data["loads"] + data["stores"] + data["stack"], 0)
                for bar, pair in zip(data["barriers"][7:11],
                                     data["middle_lds_pair_after_imma"], strict=True):
                    self.assertGreaterEqual(min(pair), bar)


if __name__ == "__main__":
    unittest.main()
