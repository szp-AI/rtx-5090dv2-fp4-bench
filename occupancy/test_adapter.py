"""Exercise the stream adapter with an in-memory Driver API substitute."""
import ctypes as ct
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "validation-20261228"
sys.path[:0] = [str(HERE), str(BASE)]
import stream_device as sd
import resident_stream as rs

IMAGE = "2db95ed9545f9e23bb32b359f81d4d9579b3120a9b397e50bbcf523ce8fbc8a2"
QUERY = "cuOccupancyMaxActiveBlocksPerMultiprocessor"
LAUNCH = "cuLaunchKernel"
CAPS = {0: 6, 14*1024: 6, 29*1024: 3}


def slot():
    # Only the four scalar kernel arguments have real storage. The streams,
    # events and buffer addresses are opaque tokens, never dereferenced.
    s = SimpleNamespace(dinput=sd.P(0x10000000), dout=sd.P(0x20000000),
                        a=0x30000000, events=[sd.P(10+i) for i in range(5)])
    s.result_all = SimpleNamespace(ctypes=SimpleNamespace(data=0x40000000))
    s.echo_all = SimpleNamespace(ctypes=SimpleNamespace(data=0x50000000))
    s.args = [sd.U(s.dinput.value + sd.PAD), sd.U(s.dinput.value + sd.PAD + sd.SKIP),
              sd.U(s.dout.value + sd.PAD), sd.J(32768)]
    s.argv = (sd.P*4)(*(ct.addressof(arg) for arg in s.args))
    return s


class Fake:
    def __init__(self, s):
        self.slot = s
        self.caps = CAPS.copy()
        self.queries = []
        self.trace = []

    def __call__(self, name, *args):
        if name == QUERY:
            out, fn, threads, size = args
            self.queries.append((fn, threads, size.value))
            out._obj.value = self.caps[size.value]
            return
        fields = tuple(getattr(v, "value", v) for v in args)
        if name == LAUNCH:
            fields += (self.slot.args[-1].value,)
        self.trace.append((name, fields))


def setup(kib):
    s = slot()
    cu = Fake(s)
    driver = object.__new__(rs.ResidentGPU)
    driver.cu, driver.fn = cu, sd.P(1)
    driver.g = dict(grid=1020, nt=256, reg=40, image=IMAGE)
    driver.upload, driver.compute, driver.download = map(sd.P, (2, 3, 4))
    driver.slots = [s]
    return driver, s, cu, dict(contract=rs.contract(kib), capacity=6)


class Adapter(unittest.TestCase):
    def test_paired_transfers(self):
        self.assertTrue(issubclass(rs.ResidentGPU, sd.GPU))
        for size, blocks in CAPS.items():
            with self.subTest(shared_bytes=size):
                driver, s, cu, doc = setup(size // 1024)
                # Run the unmodified transfer on the same tokens. Only the
                # dynamic shared-memory argument may differ in the adapter.
                base = object.__new__(sd.GPU)
                base.__dict__.update(vars(driver))
                base.cu = Fake(s)
                driver.bind(doc)
                self.assertEqual(cu.queries, [(driver.fn, 256, n) for n in CAPS])
                self.assertIs(type(doc["capacity"]), int)
                self.assertEqual(doc["capacity"], blocks)
                self.assertEqual(cu.trace, [])
                layouts = 0
                for i, rounds in enumerate((1, 32768, 32768, 1), 1):
                    base.cu.trace.clear()
                    cu.trace.clear()
                    base.transfer(s, 0, rounds=rounds)
                    expected = base.cu.trace.copy()
                    index, = [j for j, (name, _) in enumerate(expected) if name == LAUNCH]
                    args = expected[index][1]
                    self.assertEqual(args, (1, 1020, 1, 1, 256, 1, 1, 0, 3, s.argv, None, rounds))
                    expected[index] = (LAUNCH, (*args[:7], size, *args[8:]))
                    s.args[-1].value = 0
                    driver.transfer(s, 0, rounds=rounds)
                    self.assertEqual(cu.trace, expected)
                    layouts += int(rounds == 1)
                    self.assertTrue(all(type(n) is int for n in doc["launches"].values()))
                    self.assertEqual(doc["launches"], dict(shared_bytes=size, blocks=blocks,
                                                           calls=i, layout_calls=layouts))
                self.assertEqual(len(cu.queries), 3)

    def test_wrong_capacity(self):
        for size in CAPS:
            with self.subTest(bad_query_bytes=size):
                driver, _, cu, doc = setup(14)
                cu.caps[size] -= 1
                with self.assertRaises(ValueError):
                    driver.bind(doc)
                self.assertFalse(cu.trace)
        driver, _, cu, doc = setup(29)
        doc["capacity"] = 3  # The original driver reported capacity at zero bytes.
        with self.assertRaises(ValueError):
            driver.bind(doc)
        self.assertFalse(cu.trace)

    def test_geometry_changed_after_bind(self):
        for field in ("grid", "nt"):
            with self.subTest(field=field):
                driver, s, cu, doc = setup(29)
                driver.bind(doc)
                driver.g[field] -= 1
                with self.assertRaises(ValueError):
                    driver.transfer(s, 0)
                self.assertNotIn(LAUNCH, [name for name, _ in cu.trace])
                self.assertEqual(doc["launches"]["calls"], 0)

    def test_contract_and_rebinding(self):
        for field, value in (("shared_bytes", 14*1024+1), ("blocks", 3), ("image", "00"*32)):
            with self.subTest(field=field):
                driver, _, cu, doc = setup(14)
                doc["contract"][field] = value
                with self.assertRaises(ValueError):
                    driver.bind(doc)
                self.assertFalse(cu.trace)
        driver, _, cu, doc = setup(14)
        driver.bind(doc)
        with self.assertRaises(ValueError):
            driver.bind(doc)
        self.assertEqual(len(cu.queries), 3)

    def test_failed_launch_restores_dispatch(self):
        driver, s, cu, doc = setup(29)
        driver.bind(doc)

        def fail(name, *args):
            if name == LAUNCH:
                self.assertEqual(args[7], 29*1024)
                raise RuntimeError("simulated launch failure")
            return cu(name, *args)

        driver.cu = fail
        with self.assertRaisesRegex(RuntimeError, "simulated launch failure"):
            driver.transfer(s, 0, rounds=1)
        self.assertIs(driver.cu, fail)
        self.assertEqual(doc["launches"]["calls"], 0)
        self.assertEqual(doc["launches"]["layout_calls"], 0)

    def test_integer_kib_only(self):
        for kib in (False, 0.0, 14.0, 29.0, -1, 1, 15, 29*1024, "14"):
            with self.subTest(kib=kib), self.assertRaises(ValueError):
                rs.contract(kib)


if __name__ == "__main__":
    unittest.main()
