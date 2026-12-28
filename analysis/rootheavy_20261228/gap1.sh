# 試しの「分かっていないこと」: bash gap1.sh <作業の置き場> <python/ の写し> → gap1.jsonl (試しが始まるか)・rep.jsonl (2 回の再現)
# a: 200 秒で結論の出なかった 13 問 (上限 900 秒、3 本同時、結論の行で止める)。b: メモリ切れの 4 問を 1 本ずつ (同時の本数だけ減らす)。
# c: 大きい 4 問 + 新しく始まる 11 問を 2 回、同じ問題の 2 回を同時に (最後まで、上限 900 秒)
cd "$(dirname "$0")"; W=$1; export SWEEP_PY=$2 ENOMOTO_XO_PUSH_TRIAL=1; M=../../.git/measuring; printf "pid $$\nwhat rootheavy gap1\n" > $M; trap "rm -f $M" EXIT
A="highschool1-aigio neos-5104907-jarama neos-3402454-bohle"; B="Linf_520c bdry2 datt256 tpl-tub-ws1617 s82 fhnw-binschedule1 neos-3025225 rail4284 L1_sixm1000obs L2CTA3D"
case ${3:-abc} in *a*) SUF=t python3 sweep.py gap1.jsonl 900 3 $W/a miplib $A; SUF=t python3 sweep.py gap1.jsonl 900 3 $W/a mitt $B;; esac
case ${3:-abc} in *b*) for p in thk_48 thk_63 dlr1 set-cover-model; do SUF=t python3 sweep.py gap1.jsonl 900 1 $W/a mitt $p; done;; esac
case ${3:-abc} in *c*) for q in $(python3 -c '
import json
mi={json.loads(l)["p"] for l in open("collen.jsonl")}
P=["neos-5251015","savsched1","graph40-40"]+list(dict.fromkeys(json.loads(l)["p"] for l in open("cnew.jsonl")))+["woodlands09"]
for p in P: print(p+":"+("miplib" if p in mi else "mitt"))'); do p=${q%:*}; k=${q#*:}
  for r in 1 2; do FULL=1 SUF=rep$r python3 sweep.py rep.jsonl 900 1 $W/r$r $k $p & done; wait; done;; esac
