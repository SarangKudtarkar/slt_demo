# Mini SLT Framework

A small demo of a System Level Test (SLT) flow: run workloads on parts, compare results with a reference, and sort the parts into bins. One script, `slt_demo.sh`, generates the whole project.

This is a learning project. The parts, defects and clock speeds are simulated.

## Requirements

- bash
- Python 3.8 or later (standard library only)
- gcc or clang
- Optional, for Android: `adb`, the Android NDK and a device with USB debugging on

## Quick start

```bash
bash slt_demo.sh          # creates ./slt_demo, builds, tests and runs the lot
bash slt_demo.sh my_dir   # same, in a folder you choose
```

Rerunning the script overwrites the generated files, so keep your edits in a copy.

## Flow

1. Compile the C workloads.
2. Run unit tests on the binning rules.
3. Record golden signatures from a fault-free run.
4. Test the parts across the benches marked `up`.
5. Assign bins and write reports.

## Files

| File | Purpose |
|---|---|
| `workload.c` | Test kernels: cpu, mem, gpu, vpu, dpu, isp, tpu |
| `slt.py` | Runner, retries, timeouts, binning, reports |
| `test_slt.py` | Unit tests for binning |
| `config.json` | Test list, critical flags, timeouts, speed limits |
| `parts.csv` | Simulated lot with injected faults and expected bins |
| `benches.csv` | Bench status |
| `quick.sh` | Run one test by hand |
| `golden.json` | Reference signatures (generated) |
| `results.csv`, `bins.csv`, `report.html` | Outputs (generated) |

## Binning rules

Rules are checked in this order:

| Condition | Bin |
|---|---|
| A critical test (cpu, mem) fails | REJECT |
| Any test is flaky, times out or errors | RETEST |
| Speed below 2400 MHz | REJECT |
| A non-critical test fails | BIN3_DEGRADED |
| Speed 2800 MHz or higher | BIN1 |
| Otherwise | BIN2 |

## Running single tests

```bash
cd slt_demo
./quick.sh gpu
```

## Android

```bash
export ANDROID_NDK_HOME=/path/to/ndk
bash slt_demo.sh
cd slt_demo
python3 slt.py run --target adb
./quick.sh gpu adb        # with one device connected
```

## Limitations

- The subsystem tests are CPU stand-ins. They do not exercise the real GPU, VPU, DPU, ISP or TPU.
- Tested on Linux only. The Android path has not been run.
- In `adb` mode, speed is the rated maximum CPU frequency, not a measured Fmax.
- A timed-out test may keep running on the Android device.

## Possible next steps

- Voltage-frequency shmoo plots and Vmin binning
- PVT-aware leakage limits
- A real GPU test using a Vulkan compute shader
