# 試しの間の双対の目的の伸び (ENOMOTO_DEBUG_EXT_ITERLOG の theta × dj の和) を 100 反復ごとに: bash iterobj.sh <作業の置き場> <python/ の写し> <出力の置き場>
cd "$(dirname "$0")"; W=$1; export SWEEP_PY=$2 ENOMOTO_XO_PUSH_TRIAL=1 ENOMOTO_DEBUG_EXT_ITERLOG=1 SUF=iter; O=$3; mkdir -p $O
sed 's/PROGRESS main|/ITERLOG|/' sweep.py > sweep_iter.py; trap "rm -f sweep_iter.py" EXIT
python3 -c '
import json
mi={json.loads(l)["p"] for l in open("collen.jsonl")}
for p in "datt256 graph40-40 neos-631710 neos-5251015 ns1687037 neos-4532248-waihi neos-4722843-widden".split(): print("miplib" if p in mi else "mitt", p)' | xargs -P 2 -L 1 sh -c 'python3 sweep_iter.py '"$O"'/$1.jsonl 900 1 '"$W"'/$1 $0 $1 >/dev/null'
