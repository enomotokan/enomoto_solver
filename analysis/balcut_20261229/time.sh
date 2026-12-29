# 札なしの道筋の一致 → 秒の計測。BASE=札を入れる前の版の木 LOGDIR=ログの置き場 OUT=結果の置き場 (走っている間の結果をリポジトリの外に置く) bash time.sh
O=${OUT:-.}; O=$(realpath "$O"); cd "$(dirname "$0")"; A=""
for p in mzzv42z neos859080 swath1 rout 10teams binkar10_1 supportcase33 net12; do A="$A $p:1:s1:base $p:1:s1:0"; done; python3 run.py $O/path.jsonl 4 600 $A
H="mzzv42z neos859080 net12 supportcase33 swath1 swath3 rout"; G="neos-2746589-doon neos-1456979 neos-4387871-tavua"
for q in s1 q1 s2 q2 s3; do
 A=""; for p in $H $G; do A="$A $p:1:$q:0 $p:1:$q:f"; done; python3 run.py $O/time.jsonl 2 600 $A
 A=""; for p in $H tbfp-network peg-solitaire-a3 $G; do A="$A $p:4:$q:0 $p:4:$q:f"; done; python3 run.py $O/time.jsonl 1 600 $A
done
