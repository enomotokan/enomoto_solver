S=/tmp/claude-0/s/879952414304/scratchpad; unset PYTHONPATH ENOMOTO_MIP_LOG; export OPENBLAS_NUM_THREADS=1
rm -rf $S/venv37; python3.13 -m venv $S/venv37; V=$S/venv37/bin; $V/pip install -q --no-index --no-deps $S/dist_037/*.whl; $V/pip install -q pytest numpy scipy highspy==1.16.1 2>&1 | grep -v notice
cd $S/vt; cp /tmp/claude-0/s/879952414304/scratchpad/r37/tests/test_model.py .
for c in auto base v3; do echo "--- $c"; ENOMOTO_CORE=$c $V/python simple.py 2>/dev/null | grep "版\|^Status\|^optimal\|OPTIMAL"; ENOMOTO_CORE=$c $V/python -m pytest -q test_model.py 2>&1 | tail -1; done
cat > quiet.py <<'P'
from enomoto_solver import Model
m=Model(); xs=[m.add_variable(int,0,1) for _ in range(30)]
import random; g=random.Random(1)
for _ in range(8):
    w=[g.randint(5,60) for _ in xs]; m.add_constraint(sum(a*x for a,x in zip(w,xs))<=sum(w)//3)
m.set_objective(sum(g.randint(10,99)*x for x in xs),"maximize"); m.solve(log=False,threads=4)
P
echo "log=False の出力の行: $($V/python quiet.py 2>&1 | wc -l)"
cd /home/user/es_mg; export ENOMOTO_MIP_REL_GAP=1e-9
for c in base v3; do for t in 1 4; do export ENOMOTO_CORE=$c ENOMOTO_MIP_THREADS=$t; echo "== $c ${t}T"
$V/python analysis/infeas_20261224/fuzz_cutinf.py 1 3213 2>/dev/null | tail -1 | cut -c1-60
b=0; for i in $(seq 20); do $V/python analysis/highsfix_20261211/fuzz_smallcoef.py 1 1111 5 2>/dev/null | grep -qE "^bad 0 unsolved 0" || b=$((b+1)); done; echo "1111 誤り $b/20"
for k in 8012 11990 12761; do echo "bigm $k $($V/python scripts/mip_fuzz_bigm.py 1 $k 2>/dev/null| tail -1|cut -c1-90)"; done
echo "wideeq 5155 $(WIDE_EQ=all $V/python scripts/lp_fuzz_wide.py 1 5155 mip 2>/dev/null | tail -1|cut -c1-60)"
$V/python analysis/highsfix_20261211/fuzz_smallcoef.py 2000 0 5 2>/dev/null > $S/wsc37_${c}_$t.txt; echo "smallcoef 結論なし: $(grep ^UNSOLVED $S/wsc37_${c}_$t.txt | awk '{print $2}' | tr '\n' ' ')/ 不一致: $(grep ^BAD $S/wsc37_${c}_$t.txt | awk '{print $2":"$4}' | tr '\n' ' ')"; done; done
unset ENOMOTO_MIP_THREADS ENOMOTO_MIP_REL_GAP; for c in base v3; do echo "$c interior $(ENOMOTO_CORE=$c $V/python scripts/lp_fuzz_vs_highs.py 500 interior 2>/dev/null | grep -a ^bad)"; done
for c in base v3; do echo "$c 1346 4T 誤り $(for i in $(seq 20); do ENOMOTO_CORE=$c ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_THREADS=4 $V/python scripts/lp_fuzz_wide.py 1 1346 mip 2>/dev/null | grep -a '^seed'; done | wc -l)/20"; for t in 1 4; do echo "$c tailbits ${t}T $(ENOMOTO_CORE=$c $V/python $S/r37/scripts/mip_fuzz_tailbits.py 0 2000 $t 2>&1 | tail -1 | cut -c1-120)"; echo "$c unb103 ${t}T $(cd /; ENOMOTO_CORE=$c $V/python $S/mem1.py $t 103)"; done
echo "$c turama 上限20 $(cd /; ENOMOTO_CORE=$c ENOMOTO_MIP_THREADS=4 $V/python $S/hb4/scripts/run_miplib_benchmark.py --worker-ours /home/user/enomoto_solver/.miplib_cache/neos-3555904-turama.mps --time-limit 20 --threads 4 2>/dev/null | grep '^{' | tail -1 | grep -oE '"time": [0-9.]+')"; done
echo WEND
unset ENOMOTO_CORE
for c in base v3; do for t in 1 4; do echo "frac $c ${t}T $(ENOMOTO_CORE=$c ENOMOTO_MIP_THREADS=$t $V/python $S/fuzz_frac.py 2500 0 2>/dev/null | grep '^done')"; for f in mip_fuzz_components mip_fuzz_vs_highs; do rm -f $S/gbw.jsonl; echo "gapbound $f $c ${t}T $(ENOMOTO_CORE=$c ENOMOTO_MIP_THREADS=$t $V/python analysis/polishroot_20261224/fuzz_gapbound.py $f 100 $S/gbw.jsonl 2>&1 | tail -1 | cut -c1-120)"; done; done; done; echo WEND2
