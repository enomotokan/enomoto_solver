# cnt.jsonl で試しが始まった問題のうち、c8 の 8 問以外を最後まで解いて切・試しを比べる (元の並びと並べ替え 1、直列、上限 900 秒)。bash cnew.sh <作業の置き場>
cd "$(dirname "$0")"; while pgrep -f "[s]weep.py cnt" > /dev/null; do sleep 5; done
export FULL=1; M=../../.git/measuring; printf "pid $$\nwhat rootheavy cnew\n" > $M; trap "rm -f $M" EXIT; i=0
for s in "" 1; do for q in $(python3 -c '
import json
E={r["p"] for r in map(json.loads,open("c8.jsonl"))}; mi={json.loads(l)["p"] for l in open("collen.jsonl")}
for r in map(json.loads,open("cnt.jsonl")):
    if r["p"] not in E and any("left after" in x for x in r["L"]): print(r["p"]+":"+("miplib" if r["p"] in mi else "mitt"))'); do
  i=$((i+1)); p=${q%:*}; k=${q#*:}; for a in $([ $((i%2)) = 1 ] && echo off trial || echo trial off); do
    if [ $a = trial ]; then export ENOMOTO_XO_PUSH_TRIAL=1; else unset ENOMOTO_XO_PUSH_TRIAL; fi
    SUF=$a$s PERM=$s python3 sweep.py cnew.jsonl 900 1 $1 $k $p; done; done; done
