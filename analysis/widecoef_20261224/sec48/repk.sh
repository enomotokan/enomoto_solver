# repk.sh 種類 種 LAGDDの値 1本あたりの回数 : 4 本同時に、同じプロセスでくり返す
export PATH=/tmp/claude-0/s/690987479085/scratchpad/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=4 ENOMOTO_T_MIP_LAGDD=$3 PYTHONPATH=${LIB:-/tmp/claude-0/s/690987479085/scratchpad/libL}/python
[ $1 = small ] && export ENOMOTO_MIP_REL_GAP=1e-9
cd /; L=$(yes $2 | head -$4)
for k in 1 2 3 4; do python3 /tmp/claude-0/s/690987479085/scratchpad/wtn/analysis/midfuzz_20261225/wone2.py $1 $L 2>/dev/null | grep '^{' > /tmp/claude-0/s/690987479085/scratchpad/bf/repk.$k & done; wait
cat /tmp/claude-0/s/690987479085/scratchpad/bf/repk.[1-4] | python3 -c "
import sys,json,collections
c=collections.Counter()
for l in sys.stdin:
    r=json.loads(l); c[(r['status'],r['obj'] and round(r['obj'],5))]+=1
print('$1 $2 LAGDD=$3',dict(c))"
