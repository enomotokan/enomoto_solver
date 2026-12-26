S=/tmp/claude-0/s/879952414304/scratchpad
while pgrep -f '^bash /tmp/claude-0/s/879952414304/scratchpad/after35.sh' > /dev/null; do sleep 5; done
cat > $S/cxw.py <<'P'
import json,sys,enomoto_solver as e, highspy, os
sys.path.insert(0,"/home/user/es_mg/scripts")
P
for c in base v3; do n=0; b=0; cr=0; tl=0; for q in cx_100 bpc_4; do for s in 1 2 3 4 5 6 7 8 9 10; do
o=$(cd /; ENOMOTO_CORE=$c OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=4 ENOMOTO_T_MIP_SEED=$s $S/venv35/bin/python /home/user/es_mg/scripts/run_miplib_benchmark.py --worker-ours $S/cx/$q.mps --time-limit 10 --threads 4 2>/dev/null | grep '^{' | tail -1); echo "$c $q $s $o"; done; done; done
echo CXW_END
