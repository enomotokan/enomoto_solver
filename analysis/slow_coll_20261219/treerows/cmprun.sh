#!/bin/bash
# TREEROWS の新しい形 (V、既定 abc) を今の ab と比べる: k16x240b (1T・4T)、bienst2 (1T・4T・種 1・2)、カットに頼る 10 問 (1T・4T)。600 秒、1 本ずつ順に (済んだものは飛ばす)
# ab の側は k16_600.txt・bien_600.txt・P58 (res_p58_s0/s1.jsonl) にある。結果は cmp_$V.txt、ログは cmp_$V/
cd "$(dirname "$0")"
V=${V:-abc}
C=/home/user/enomoto_solver/.miplib_cache
GD=$(git rev-parse --git-dir); printf "pid %s\nwhat slow_coll treerows cmp %s\n" $$ $V > "$GD/measuring"
mkdir -p cmp_$V
one() { key="$1"; f=$2; th=$3; s=$4; grep -q "^$key " cmp_$V.txt 2>/dev/null && return
  echo "$key $(SEED=$s python3 ../tsrun2.py /home/user/es_slow $C/$f.mps $th 600 cmp_$V/${f}_t${th}_s$s.err ENOMOTO_MIP_TREEROWS=$V)" >> cmp_$V.txt; gzip -f cmp_$V/${f}_t${th}_s$s.err; }
for th in 1 4; do one "k16x240b t$th s1" k16x240b $th 1; done
for th in 1 4; do for s in 1 2; do one "bienst2 t$th s$s" bienst2 $th $s; done; done
# 2026-12-21: KB_ONLY=1 で k16x240b・bienst2 だけ (V=bc で a を抜いた形の得を分ける、HEAD5 の依頼)
if [ -z "${KB_ONLY:-}" ]; then
# カットに頼る 10 問は P58 (run.py) と回し方が違うので、ab も同じ台本で回す (cmp_ab.txt)
for th in 1 4; do for p in neos-911970 mik-250-20-75-4 noswot timtab1 pk1 neos5 neos-860300 nw04 misc07 binkar10_1; do
  one "$p t$th s1" $p $th 1; V0=$V; V=ab; mkdir -p cmp_ab; one "$p t$th s1" $p $th 1; V=$V0; done; done
fi
rm -f "$GD/measuring"
echo cmp-done
