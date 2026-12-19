#!/bin/bash
# SYMKEEP の悪化が運かを確かめる計測 (親 HEAD5 経由の利用者の依頼、12-09)。手伝いの台で、リポジトリの根から:
#   bash analysis/symkeep_20261209/luck_run.sh <A|B>
# 版は 744efbb86 以降 (ブランチの先端で `pip install -e .` してから回す)。同時に 1 つ (ほかの計測・ビルドと重ねない)。
# 腕: def = 既定、cx = ENOMOTO_MIP_SYMKEEP=cx (tags.json)。同じ (問題, 種) の 2 腕は続けて同じ台で回す。
# 1) 対称性のある 32 問の半分 (16 問) × 種 1・2・3 × 2 腕、1T、60 秒
# 2) 名指しの問題 (A: ns1116954・noswot・ns1208400、B: mas74・mas76) × 種 1 × 2 腕、1T、300 秒
# 結果は analysis/symkeep_20261209/res_luck_<A|B>.jsonl (run.py が同じ名前の行を飛ばすので、止まっても同じ呼び方で続きから回る)。
set -u
cd "$(dirname "$0")/../.."
S=${1:?A か B}
case $S in
  A) P="assign1-5-8 chromaticindex512-7 cvs16r128-89 neos-1456979 ns1116954 fhnw-binpack4-4 misc07 cod105 mzzv42z noswot ns1208400 rout neos-827175 air03 fiber sp150x300d"
     N="ns1116954 noswot ns1208400" ;;
  B) P="blp-ar98 chromaticindex1024-7 mas74 neos5 wachplan neos-911970 timtab1 qiu physiciansched6-2 nw04 mas76 graph20-20-1rand neos8 neos-960392 blend2 p0201"
     N="mas74 mas76" ;;
  *) echo "A か B"; exit 1 ;;
esac
export OUT=res_luck_$S.jsonl
a=()
for s in 1 2 3; do for p in $P; do a+=("$p:1:$s:def" "$p:1:$s:cx"); done; done
TL=60 python3 analysis/symkeep_20261209/run.py "${a[@]}"
b=()
for p in $N; do b+=("$p:1:1:def" "$p:1:1:cx"); done
TL=300 python3 analysis/symkeep_20261209/run.py "${b[@]}"
