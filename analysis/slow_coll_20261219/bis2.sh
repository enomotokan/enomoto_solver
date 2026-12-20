#!/bin/bash
# 2 回目 (NODEROWS_ADAPT=0 を固定、f281fa7b8 は良し・先端は悪し)。git bisect run 用 (作業木 /home/user/es_bis、--first-parent): ビルドして gaula の 1T 種 3・上限 450 秒が最適で終われば良し
# (0.2.1 = 74c9e6092 は 181.7 秒、先端 749d48962 は 900 秒で時間切れ)
D=/home/user/enomoto_solver/analysis/slow_coll_20261219
cd /home/user/es_bis
cargo build --release > $D/logs/bisbuild.log 2>&1 || exit 125
so=$(ls target/release/lib_core.so 2>/dev/null) || exit 125
cp $so python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
line=$(WT=/home/user/es_bis PYP=/home/user/es_bis/python S=3 TL=450 OUT=$D/logs/bis2 bash $D/rootcmp.sh ENOMOTO_MIP_NODEROWS_ADAPT=0)
echo "$(git rev-parse --short HEAD) $(git log -1 --format=%ad --date=short) $line" >> $D/bis2.txt
st=$(echo "$line" | sed -n 's/^[^|]*| \([a-z_]*\) .*/\1/p')
[ -z "$st" ] && exit 125
[ "$st" = optimal ] && exit 0 || exit 1
