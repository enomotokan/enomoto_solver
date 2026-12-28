# 試しの間の単体の進み (1000 反復ごとの主実行不能の行数) を見る (試しの終わりで止める、3 本同時、時間の計測ではない): bash gap3.sh <作業の置き場> <python/ の写し> → prog.jsonl
cd "$(dirname "$0")"; W=$1; export SWEEP_PY=$2 ENOMOTO_XO_PUSH_TRIAL=1 ENOMOTO_DEBUG_PROGRESS=1 SUF=prog; M=../../.git/measuring; printf "pid $$\nwhat rootheavy gap3\n" > $M; trap "rm -f $M" EXIT
python3 -c '
import json
mi={json.loads(l)["p"] for l in open("collen.jsonl")}
for p in "datt256 graph40-40 neos-631710 savsched1 neos-5251015 ns1687037 gfd-schedulen180f7d50m30k18 neos-4532248-waihi neos-4722843-widden cryptanalysiskb128n5obj14 chromaticindex1024-7 stormG2_1000".split(): print("miplib" if p in mi else "mitt", p)' | xargs -P 3 -L 1 sh -c 'python3 sweep.py prog.jsonl 900 1 '"$W"'/$1 $0 $1'
