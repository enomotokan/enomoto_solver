export PATH=/tmp/claude-0/s/690987479085/scratchpad/venv/bin:$PATH
while ! grep -q okt /tmp/claude-0/s/690987479085/scratchpad/bf/b5.txt; do sleep 5; done
bash /tmp/claude-0/s/690987479085/scratchpad/bf/ctN.sh > /tmp/claude-0/s/690987479085/scratchpad/bf/ctN.txt 2>&1
export PYTHONPATH=/tmp/claude-0/s/690987479085/scratchpad/libN/python TMPD=/tmp/claude-0/s/690987479085/scratchpad
one() { [ $1 = 0 ] && export WFZ_ENV="ENOMOTO_T_DUALEQ_ABS=1 ENOMOTO_T_FORCING_WHOLE=0 ENOMOTO_T_AXPY_KEEP=1 ENOMOTO_T_DOUBLETON_TERM_RANGE=1 ENOMOTO_T_COEF_TIGHTEN_EXACT=0 ENOMOTO_T_MIP_INT_ROWERR=7 ENOMOTO_T_IMPLIED_ROUND=0"
python3 /tmp/claude-0/s/690987479085/scratchpad/wtn/analysis/midfuzz_20261225/wfz.py $2 $3 1000 $4 > /tmp/claude-0/s/690987479085/scratchpad/bf/fzQ/$1_$2_$4_$3.jsonl 2>/dev/null; echo "$* rc=$?" >> /tmp/claude-0/s/690987479085/scratchpad/bf/fzQ/log.txt; }; export -f one
(for a in $(seq 9310000 1000 9319000) $(seq 9330000 1000 9349000); do for d in 0 1; do echo $d small $a 1; done; done
for a in 9310000 9311000 9340000 9341000; do for d in 0 1; do echo $d wide $a 1; echo $d wide $a 4; echo $d small $a 4; done; done) | xargs -P 3 -L1 bash -c 'one "$@"' _
cat /tmp/claude-0/s/690987479085/scratchpad/bf/fzQ/1_small_*.jsonl | python3 -c "
import sys,json
print(*sorted({r['seed'] for r in map(json.loads,sys.stdin) if r['kind']!='summary'}),sep='\n')" > /tmp/claude-0/s/690987479085/scratchpad/bf/ewQ.seeds
rm -f /tmp/claude-0/s/690987479085/scratchpad/bf/ewQ.[0-9]*; cd /; xargs -P 4 -n 20 bash -c 'timeout 300 python3 $TMPD/bf/ewj.py "$@" >> $TMPD/bf/ewQ.$$ 2>/dev/null' _ < /tmp/claude-0/s/690987479085/scratchpad/bf/ewQ.seeds
echo fz >> /tmp/claude-0/s/690987479085/scratchpad/bf/allQ.txt
python3 /tmp/claude-0/s/690987479085/scratchpad/bf/path58j.py /tmp/claude-0/s/690987479085/scratchpad/libN/python 3 > /tmp/claude-0/s/690987479085/scratchpad/bf/path58j.txt 2>&1
echo end >> /tmp/claude-0/s/690987479085/scratchpad/bf/allQ.txt
