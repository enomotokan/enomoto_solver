#!/bin/bash
# 段 2 の秒の測り (README 4 節)。直列。済みの行は飛ばすので、止めても続きから走る: bash run2.sh A1|A2|B|C|V
# 計測の間は印 (.git/measuring) を置き、push_checked.sh を止める
set -u; cd "$(dirname "$0")"; G=$(git rev-parse --git-dir); printf 'pid %s\nwhat cycrule %s\n' $$ "$1" > "$G/measuring"; trap 'rm -f "$G/measuring"' EXIT
Q=240,241; W=${OUT:-.}  # OUT: B・C の出力の置き場 (測りの途中に作業木を汚さないよう外に書き、終わってから写す)
case $1 in
A1) for t in 1 4; do python3 bench.py bench.jsonl 180 $t 1,2,3 $Q 0,c,m,cm swath1 swath3; done;;
A2) for t in 1 4; do python3 bench.py bench.jsonl 120 $t 1,2,3 $Q 0,c fhnw-binpack4-48 noswot fhnw-binpack4-4 piperout-08 piperout-27 neos-3046615-murg timtab1 mc11; done;;
B) python3 bench.py $W/bench_b.jsonl 60 1 1,2,3 "" 0,c icir97_tension ic97_potential graphdraw-domain glass4 neos-4338804-snowy neos-5107597-kakapo supportcase26 CMS750_4 roll3000 supportcase33 lectsched-5-obj neos-1456979 neos-3656078-kumeu satellites2-40 satellites2-60-fs nexp-150-20-8-5;;
V) shift; for t in 1 4; do python3 bench.py bench_v.jsonl 180 $t 4,5,6 242,243 0,c "$@"; done;;  # 確かめ直し: run2.sh V 問題 ...
C) for t in 1 4; do for r in 1 2 3; do for a in 0 1; do echo "# th $t rep $r cyc $a"; ENOMOTO_MIP_CYCRULE=$a PYTHONPATH=${CYC_SRC:-/home/user/es_cyc}/python OPENBLAS_NUM_THREADS=1 python3 ring.py $t 60 $(seq 10000 10199) 10035 40163; done; done; done > $W/ring_sec.txt;;
esac
