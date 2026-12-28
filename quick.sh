#!/usr/bin/env bash
# ./quick.sh <test> [linux|adb]
set -euo pipefail
cd "$(dirname "$0")"
test="${1:?usage: ./quick.sh <cpu|mem|gpu|vpu|dpu|isp|tpu> [linux|adb]}"
if [ "${2:-linux}" = adb ]; then
    adb shell mkdir -p /data/local/tmp/slt
    adb push workload_android /data/local/tmp/slt/workload >/dev/null
    adb shell "chmod 755 /data/local/tmp/slt/workload && /data/local/tmp/slt/workload $test"
else
    ./workload "$test"
fi
