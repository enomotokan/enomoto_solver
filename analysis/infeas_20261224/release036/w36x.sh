S=/tmp/claude-0/s/879952414304/scratchpad; V=$S/venv36/bin/python; cd $S/r36w
$V -c 'import enomoto_solver as e; print(e.__file__, e.__version__)' | sed 's#.*site-packages##'
for c in base v3; do for t in 1 4; do echo "$c ${t}T expr $(ENOMOTO_CORE=$c $V fuzz_expr.py 0 1000 $t | tail -1) / tailbits $(ENOMOTO_CORE=$c $V $S/r36/scripts/mip_fuzz_tailbits.py 0 1000 $t | tail -1)"; done; done
for c in base v3; do for q in cx_100 bpc_4; do for s in 1 2 3 4 5; do echo "$c $q $s $(cd /; ENOMOTO_CORE=$c ENOMOTO_MIP_THREADS=4 ENOMOTO_T_MIP_SEED=$s $V /home/user/es_mg/scripts/run_miplib_benchmark.py --worker-ours $S/cx/$q.mps --time-limit 10 --threads 4 2>/dev/null | grep '^{' | tail -1 | cut -c1-140)"; done; done; done
