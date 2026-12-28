import unittest
import slt


def res(**bad):
    return [{"test": t, "status": bad.get(t, "PASS")} for t in slt.CFG["tests"]]


class Binning(unittest.TestCase):
    def test_speed_bins(self):
        self.assertEqual(slt.assign_bin(res(), 2800), "BIN1")
        self.assertEqual(slt.assign_bin(res(), 2799), "BIN2")
        self.assertEqual(slt.assign_bin(res(), 2399), "REJECT")

    def test_failures(self):
        self.assertEqual(slt.assign_bin(res(cpu="FAIL"), 3000), "REJECT")
        self.assertEqual(slt.assign_bin(res(gpu="FAIL"), 3000), "BIN3_DEGRADED")
        self.assertEqual(slt.assign_bin(res(isp="TIMEOUT"), 3000), "RETEST")

    def test_critical_fail_beats_retest(self):
        self.assertEqual(slt.assign_bin(res(mem="FAIL", isp="TIMEOUT"), 3000), "REJECT")


if __name__ == "__main__":
    unittest.main()
