#!/bin/bash
# 直し (ENOMOTO_T_POLISH_NEED_FINAL) の確かめ一式 (リポジトリの根から: bash analysis/objint159_20261211/check.sh)。
# cargo test・check_default・HIGHSFIX の fuzz 一式 (本当の 1T・4T)・fuzz_objint の 4T を PRELCG=0・ROOTLCG=0 で 3 回・1T の決定性。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
D=analysis/objint159_20261211
echo "== cargo test"
LD_LIBRARY_PATH=/usr/local/lib cargo test --release --config 'target.x86_64-unknown-linux-gnu.rustflags=["-C","link-arg=-L/usr/local/lib","-C","link-arg=-lpython3.13"]' 2>&1 | grep -E "^test result|FAILED|panicked" | head -5
echo "== check_default"
python analysis/protoscreen_20261124/check_default.py 2>&1 | tail -7
echo "== fuzz 一式 (highsfix_20261211/fuzz.sh)"
L=$D/fuzz_logs bash analysis/highsfix_20261211/fuzz.sh
echo "== fuzz_objint 4T、PRELCG=0・ROOTLCG=0 (根で解き切らない形)"
for i in 1 2 3; do ENOMOTO_MIP_THREADS=4 ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_PRELCG=0 ENOMOTO_MIP_ROOTLCG=0 python3 analysis/objint_20261112/fuzz_objint.py 1000 0 2>&1 | tail -1; done
echo "== 決定性 (1T)"
python $D/det.py
echo check-done
