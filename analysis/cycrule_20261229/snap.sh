#!/bin/bash
# 今の src を組んで、計測用の写し (既定 /home/user/es_cyc) に置く: bash snap.sh [置き場]
set -eu
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"; S=${1:-/home/user/es_cyc}
cargo build --release 2>&1 | grep -E "^error|Finished" ; mkdir -p "$S/python"; cp -r python/enomoto_solver "$S/python/"
cp target/release/lib_core.so "$S/python/enomoto_solver/_core.$(python3 -c "import sysconfig; print(sysconfig.get_config_var('SOABI'))").so"; git diff HEAD --stat -- src > "$S/diff.txt"; git rev-parse HEAD >> "$S/diff.txt"; echo ok
