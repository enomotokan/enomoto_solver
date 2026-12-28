export PATH=/tmp/claude-0/s/690987479085/scratchpad/venv/bin:$PATH
while ! grep -q okt /tmp/claude-0/s/690987479085/scratchpad/bf/b5.txt; do sleep 5; done
bash /tmp/claude-0/s/690987479085/scratchpad/bf/ctN.sh > /tmp/claude-0/s/690987479085/scratchpad/bf/ctN.txt 2>&1
export PYTHONPATH=/tmp/claude-0/s/690987479085/scratchpad/libN/python TMPD=/tmp/claude-0/s/690987479085/scratchpad
one() { [ $1 = 0 ] && export WFZ_ENV="ENOMOTO_T_DUAL_RANGE_ONESIDED=0 ENOMOTO_T_MIP_PAIR_VALUE=0"
python3 /tmp/claude-0/s/690987479085/scratchpad/wtn/analysis/midfuzz_20261225/wfz.py $2 $3 1000 $4 > /tmp/claude-0/s/690987479085/scratchpad/bf/fzS/$1_$2_$4_$3.jsonl 2>/dev/null; echo "$* rc=$?" >> /tmp/claude-0/s/690987479085/scratchpad/bf/fzS/log.txt; }; export -f one
(for a in $(seq 9310000 1000 9319000) $(seq 9330000 1000 9349000); do for d in 1; do echo $d small $a 1; done; done
for a in 9310000 9311000 9340000 9341000; do for d in 1; do echo $d wide $a 1; echo $d wide $a 4; echo $d small $a 4; done; done) | xargs -P 4 -L1 bash -c 'one "$@"' _
cat /tmp/claude-0/s/690987479085/scratchpad/bf/fzS/1_small_*.jsonl | python3 -c "
import sys,json
print(*sorted({r['seed'] for r in map(json.loads,sys.stdin) if r['kind']!='summary'}),sep='\n')" > /tmp/claude-0/s/690987479085/scratchpad/bf/ewS.seeds
rm -f /tmp/claude-0/s/690987479085/scratchpad/bf/ewS.[0-9]*; cd /; xargs -P 4 -n 20 bash -c 'timeout 300 python3 $TMPD/bf/ewj.py "$@" >> $TMPD/bf/ewS.$$ 2>/dev/null' _ < /tmp/claude-0/s/690987479085/scratchpad/bf/ewS.seeds
echo fz >> /tmp/claude-0/s/690987479085/scratchpad/bf/allS.txt
python3 /tmp/claude-0/s/690987479085/scratchpad/bf/path58k.py /tmp/claude-0/s/690987479085/scratchpad/libN/python 3 > /tmp/claude-0/s/690987479085/scratchpad/bf/path58k.txt 2>&1
echo end >> /tmp/claude-0/s/690987479085/scratchpad/bf/allS.txt
