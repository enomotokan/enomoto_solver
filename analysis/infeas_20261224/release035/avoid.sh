S=/tmp/claude-0/s/879952414304/scratchpad
while pgrep -f '^bash /tmp/claude-0/s/879952414304/scratchpad/cxwheel.sh' > /dev/null; do sleep 5; done
cd /home/user/es_mg; export OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/v35f/python
for t in 1 4; do export ENOMOTO_MIP_THREADS=$t
for a in X=0 ENOMOTO_MIP_NO_PRESOLVE=1 ENOMOTO_T_PRESOLVE_INT_INWARD=0; do
for k in 8804 9629; do echo "frac $k ${t}T $a | $(env $a timeout 200 python3 $S/fuzz_frac.py 1 $k 2>/dev/null | grep -a '^done')"; done
export ENOMOTO_MIP_REL_GAP=1e-9
echo "wideeq 5832 ${t}T $a | $(env WIDE_EQ=all $a timeout 200 python3 scripts/lp_fuzz_wide.py 1 5832 mip 2>/dev/null | grep -a '^seed\|^bad' | tr '\n' ' ')"
for s in 0 10 41 69 92 94; do echo "804 種 $s ${t}T $a | $(env ENOMOTO_T_MIP_SEED=$s $a timeout 200 python3 scripts/lp_fuzz_wide.py 1 804 mip 2>/dev/null | grep -a '^seed\|^bad' | tr '\n' ' ')"; done
unset ENOMOTO_MIP_REL_GAP
done; done; echo AVOID_END
