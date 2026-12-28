S=/tmp/claude-0/s/690987479085/scratchpad; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/libN/python S; cd /
(seq 0 100 1900; seq 9310000 100 9312900) | xargs -P 4 -I{} bash -c 'python3 $S/bf/repx.py {} 100 30 2>/dev/null | grep "^{" > $S/bf/rxA/{}'
echo end > $S/bf/rxA.done
