#!/bin/bash
# 今の src を組み、python の写しを /home/user/grp/v に置く (計測の版が merge で動かないように)。pip install -e . と同じ cargo の呼び方 1 回だけで済ませ、python/ の .so も同じものにする。引数 1 で置き場を変えられる
set -e; D=${1:-/home/user/grp/v}; cd "$(dirname "$0")/../.."; cargo rustc --profile release --features pyo3/extension-module --lib --crate-type cdylib 2>&1 | grep -E "^error|Finished" -A8
S=python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; cp --remove-destination target/release/lib_core.so $S
rm -rf $D.new; mkdir -p $D.new; cp -r python $D.new/; echo "$(git rev-parse --short HEAD)$(git diff --quiet HEAD -- src || echo +$(git diff HEAD -- src | sha1sum | cut -c1-8))" > $D.new/VERSION; rm -rf $D; mv $D.new $D; cat $D/VERSION
