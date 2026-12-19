#!/bin/bash
# git bisect run 用: ビルドして pg の根のカットの終わりの界で良し悪しを決める (良し: > -8800)
cd /home/user/es_bis
cargo build --release > /tmp/claude-0/s/068051627651/scratchpad/bisbuild.log 2>&1 || exit 125
so=$(ls target/release/lib_core.so 2>/dev/null) || exit 125
cp $so python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
line=$(PYP=/home/user/es_bis/python P=pg TL=15 OUT=/tmp/claude-0/s/068051627651/scratchpad/bis bash /home/user/enomoto_solver/analysis/slow240e_20261219/rootcmp.sh)
echo "$(git rev-parse --short HEAD) $line" >> /tmp/claude-0/s/068051627651/scratchpad/bis.txt
v=$(echo "$line" | sed -n 's/.*-> \(-\?[0-9.e+-]*\) | tree.*/\1/p')
[ -z "$v" ] && exit 125
python3 -c "import sys; sys.exit(0 if float('$v') > -8800 else 1)"
