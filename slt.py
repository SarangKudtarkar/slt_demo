#!/usr/bin/env python3
import argparse, csv, html, json, subprocess, sys, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

CFG = json.load(open("config.json"))
REMOTE = "/data/local/tmp/slt"


def sh(cmd, timeout):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


class LinuxTarget:
    def __init__(self, part):
        self.name, self.fmax = part["part"], int(part["fmax_mhz"])
        self.fault = part.get("fault") or ""

    def run(self, test, attempt, timeout):
        cmd = ["./workload", test]
        kind, _, where = self.fault.partition(":")
        if where == test:
            if kind == "flip" or (kind == "flaky" and attempt == 0):
                cmd.append("--flip")
            elif kind == "hang":
                cmd.append("--hang")
        return sh(cmd, timeout)


class AdbTarget:
    def __init__(self, serial):
        self.name = serial
        for args in (["shell", "mkdir", "-p", REMOTE],
                     ["push", "workload_android", REMOTE + "/workload"],
                     ["shell", "chmod", "755", REMOTE + "/workload"]):
            r = self.adb(args, 60)
            if r.returncode:
                sys.exit(f"{serial}: adb {args[0]} failed: {r.stderr.strip()}")
        # Rated max CPU clock, not a measured Fmax.
        r = self.adb(["shell", "cat /sys/devices/system/cpu/cpu*/cpufreq/cpuinfo_max_freq"], 20)
        self.fmax = max((int(v) // 1000 for v in r.stdout.split() if v.isdigit()), default=0)

    def adb(self, args, timeout):
        return sh(["adb", "-s", self.name] + args, timeout)

    def run(self, test, attempt, timeout):
        return self.adb(["shell", f"{REMOTE}/workload {test}"], timeout)


def run_test(target, test, golden):
    spec, history, start = CFG["tests"][test], [], time.time()
    for attempt in range(CFG["max_retries"] + 1):
        try:
            r = target.run(test, attempt, spec["timeout_s"])
            sig = r.stdout.strip().replace("SIG=", "")
            if r.returncode != 0:
                history.append("ERROR")
            else:
                history.append("PASS" if sig == golden[test] else "FAIL")
        except subprocess.TimeoutExpired:
            history.append("TIMEOUT")
        if history[-1] == "PASS":
            break
    status = history[-1]
    if status == "PASS" and len(history) > 1:
        status = "FLAKY"
    return {"part": target.name, "test": test, "status": status,
            "attempts": len(history), "seconds": round(time.time() - start, 2)}


def assign_bin(results, fmax):
    status = {r["test"]: r["status"] for r in results}
    failed = [t for t, s in status.items() if s == "FAIL"]
    if any(CFG["tests"][t]["critical"] for t in failed):
        return "REJECT"
    if any(s in ("FLAKY", "TIMEOUT", "ERROR") for s in status.values()):
        return "RETEST"
    if fmax < CFG["bin2_min_mhz"]:
        return "REJECT"
    if failed:
        return "BIN3_DEGRADED"
    return "BIN1" if fmax >= CFG["bin1_min_mhz"] else "BIN2"


def run_part(target, golden, bench):
    results = [run_test(target, t, golden) for t in CFG["tests"]]
    for r in results:
        r["bench"] = bench
    verdict = assign_bin(results, target.fmax)
    print(f"  {bench:8} {target.name:12} {target.fmax:5} MHz -> {verdict}", flush=True)
    return results, {"part": target.name, "bench": bench, "fmax_mhz": target.fmax,
                     "bin": verdict,
                     "failures": " ".join(f"{r['test']}:{r['status']}" for r in results
                                          if r["status"] != "PASS")}


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def write_html(path, bins):
    head = "".join(f"<th>{k}</th>" for k in bins[0])
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in b.values())
                   + "</tr>" for b in bins)
    with open(path, "w") as f:
        f.write("<!doctype html><meta charset=utf-8><title>SLT report</title>"
                "<style>body{font-family:sans-serif}td,th{border:1px solid #999;padding:4px 10px}"
                "table{border-collapse:collapse}</style>"
                f"<h2>SLT lot report</h2><table><tr>{head}</tr>{body}</table>")


def make_golden():
    golden = {}
    for t in CFG["tests"]:
        r = sh(["./workload", t], 30)
        r.check_returncode()
        golden[t] = r.stdout.strip().replace("SIG=", "")
    json.dump(golden, open("golden.json", "w"), indent=2)
    print("golden.json written from the reference (fault-free) run")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["golden", "run"])
    ap.add_argument("--target", choices=["linux", "adb"], default="linux")
    args = ap.parse_args()
    if args.cmd == "golden":
        return make_golden()

    golden = json.load(open("golden.json"))
    benches = [b["bench"] for b in csv.DictReader(open("benches.csv")) if b["status"] == "up"]
    if args.target == "linux":
        parts = list(csv.DictReader(open("parts.csv")))
        targets = [LinuxTarget(p) for p in parts]
    else:
        lines = sh(["adb", "devices"], 20).stdout.splitlines()[1:]
        targets = [AdbTarget(l.split()[0]) for l in lines if l.split()[1:] == ["device"]]
    if not targets or not benches:
        sys.exit("need at least one part/device and one bench marked 'up'")

    # One worker per bench; parts on the same bench run one after another.
    queues = {b: targets[i::len(benches)] for i, b in enumerate(benches)}
    with ThreadPoolExecutor(len(benches)) as pool:
        done = pool.map(lambda b: [run_part(t, golden, b) for t in queues[b]], benches)
        out = [item for bench_out in done for item in bench_out]

    results = [r for res, _ in out for r in res]
    bins = sorted((b for _, b in out), key=lambda b: b["part"])
    write_csv("results.csv", results)
    write_csv("bins.csv", bins)
    write_html("report.html", bins)

    count = Counter(b["bin"] for b in bins)
    good = sum(n for k, n in count.items() if k.startswith("BIN"))
    print("\nBin summary:", dict(sorted(count.items())))
    print(f"Yield (BIN1-3): {good}/{len(bins)} = {100 * good / len(bins):.1f}%")

    if args.target == "linux":      # self-check of the framework on the simulated lot
        got = {b["part"]: b["bin"] for b in bins}
        wrong = [p["part"] for p in parts if got[p["part"]] != p["expected"]]
        if wrong:
            sys.exit(f"SELF-CHECK FAILED for {wrong}")
        print("Self-check: all parts landed in their expected bin")


if __name__ == "__main__":
    main()
