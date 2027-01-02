#!/bin/bash
# 今の src を組み、python の写しを /home/user/grp/v に置く (計測の版が merge で動かないように)。pip install -e . と同じ cargo の呼び方 1 回だけで済ませ、python/ の .so も同じものにする
set -e; cd "$(dirname "$0")/../.."; cargo rustc --profile release --features pyo3/extension-module --lib --crate-type cdylib 2>&1 | grep -E "^error|Finished" -A8
S=python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; cp --remove-destination target/release/lib_core.so $S
rm -rf /home/user/grp/v.new; mkdir -p /home/user/grp/v.new; cp -r python /home/user/grp/v.new/; echo "$(git rev-parse --short HEAD)$(git diff --quiet HEAD -- src || echo +$(git diff HEAD -- src | sha1sum | cut -c1-8))" > /home/user/grp/v.new/VERSION; rm -rf /home/user/grp/v; mv /home/user/grp/v.new /home/user/grp/v; cat /home/user/grp/v/VERSION
