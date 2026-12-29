# 札なしの道筋の一致 → 秒の計測 (README 4 節)。BASE=札を入れる前の版の木 LOGDIR=ログの置き場 OUT=結果の置き場 (走っている間の結果をリポジトリの外に置く) bash time.sh
O=${OUT:-.}; O=$(realpath "$O"); cd "$(dirname "$0")"; A=""; export MARK=1
for p in mzzv42z neos859080 swath1 rout 10teams binkar10_1 supportcase33 net12; do A="$A $p:1:s1:base $p:1:s1:0"; done; for p in mzzv42z net12; do A="$A $p:1:s1:f"; done; python3 run.py $O/path.jsonl 4 600 $A
a(){ for p in $1; do for q in $3; do printf " $p:$2:$q:0 $p:$2:$q:f"; done; done; }
python3 run.py $O/time.jsonl 4 600 $(a "neos859080 rout swath1 neos-1456979 supportcase33 swath3" 1 "s1 q1")
python3 run.py $O/time.jsonl 1 600 $(a "neos859080 rout swath1 neos-1456979 supportcase33 swath3" 4 "s1 q1") $(a tbfp-network 4 s1)
D=neos-2746589-doon; python3 run.py $O/time.jsonl 1 600 $(a $D 4 "s1 s2 s3 s4") $(for s in s1 s2; do printf " $D:4:$s:0+c2011.95 $D:4:$s:f+c2011.95"; done)
python3 run.py $O/time.jsonl 4 600 $(a "neos-4387871-tavua tbfp-network peg-solitaire-a3 satellites2-40 satellites2-60-fs neos-3216931-puriri neos-3656078-kumeu" 1 s1)
# 害が見えた問題 (s1・q1 の比の幾何平均が 1.1 以上: swath3 4T、swath1 4T と 1T、supportcase33 1T、neos859080 1T) に種を足す
python3 run.py $O/time.jsonl 4 600 $(a "swath3 swath1 supportcase33 neos859080" 1 "s2 q2 s3")
python3 run.py $O/time.jsonl 1 600 $(a "swath3 swath1 supportcase33" 4 "s2 q2 s3")
echo ALLDONE
