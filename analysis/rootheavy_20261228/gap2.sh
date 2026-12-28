# datt256 の切・試しを最後まで (上限 1800 秒、直列) と、L2CTA3D を 1 本で: bash gap2.sh <作業の置き場> <python/ の写し> → gap2.jsonl
cd "$(dirname "$0")"; W=$1; export SWEEP_PY=$2; M=../../.git/measuring; printf "pid $$\nwhat rootheavy gap2\n" > $M; trap "rm -f $M" EXIT
ENOMOTO_XO_PUSH_TRIAL=1 SUF=t1 python3 sweep.py gap2.jsonl 900 1 $W/a mitt L2CTA3D
ENOMOTO_XO_PUSH_TRIAL=1 FULL=1 SUF=trial python3 sweep.py gap2.jsonl 1800 1 $W/a mitt datt256
FULL=1 SUF=off python3 sweep.py gap2.jsonl 1800 1 $W/a mitt datt256
