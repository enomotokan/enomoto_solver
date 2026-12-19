#!/usr/bin/env bash
# 一時の診断 (調べが済んだら消す、HEAD5 の依頼 2026-12-19): macOS x86_64 の PGO の計測用の版が最初の solve で落ちる件。
# 計測用の版 (gen-base、build_dist_wheel.sh と同じ作り) を 1 回作り、学習の最初の問題を
# (A) そのまま、(B) RUST_MIN_STACK=256MiB、(C) lldb の下で回して全スレッドのバックトレースを出す。
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
W=$ROOT/target/diag; rm -rf "$W"; mkdir -p "$W/raw"
export CARGO_PROFILE_RELEASE_LTO=fat CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1 PYTHONUTF8=1
RUSTFLAGS="-Cprofile-generate=$W/raw" CARGO_TARGET_DIR="$ROOT/target/dist-gen" maturin build --release $MATURIN_ARGS --out "$W/whl" > "$W/build.log" 2>&1 || { tail -40 "$W/build.log"; exit 1; }
python -m venv "$W/venv"; "$W/venv/bin/python" -m pip install -q --no-index --no-deps "$W"/whl/*.whl
P="$W/venv/bin/python"
T="$ROOT/scripts/pgo_train.py --time-limit 10 --threads 1 --seeds 1"
echo "== ulimit -s: $(ulimit -s)"
echo "== (A) そのまま"; (cd "$W" && "$P" -X faulthandler $T 2>&1 | tail -15); echo "rc A: ${PIPESTATUS[0]}"
echo "== (B) RUST_MIN_STACK=268435456"; (cd "$W" && RUST_MIN_STACK=268435456 "$P" -X faulthandler $T 2>&1 | tail -15); echo "rc B: ${PIPESTATUS[0]}"
echo "== (C) lldb"
(cd "$W" && lldb --batch -o "process handle SIGSEGV -s true -p false" -o run -o "thread list" -o "bt 60" -o "bt all 12" -k "bt 60" -k quit -- "$P" $T 2>&1 | grep -v "^\s*$" | head -400)
echo "== (D) 4 スレッド、RUST_MIN_STACK=268435456"; (cd "$W" && RUST_MIN_STACK=268435456 "$P" -X faulthandler "$ROOT/scripts/pgo_train.py" --time-limit 10 --threads 1,4 2>&1 | tail -30); echo "rc D: ${PIPESTATUS[0]}"
exit 0
