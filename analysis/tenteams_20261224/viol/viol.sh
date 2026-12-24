# FJ の 1 回ごとの「破れた行の数の最小」の並び (FJ_DEBUG、h、1T)
S=/tmp/claude-0/s/665208778945/scratchpad; cd /
v(){ env OPENBLAS_NUM_THREADS=1 PYTHONPATH=/home/user/es_dom/python ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=$2 ENOMOTO_T_EXT_CUTOFF_EVERY=$2 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_SUBMIP_VERBOSE=1 ENOMOTO_MIP_FJ_DEBUG=1 ENOMOTO_MIP_HEUR1T=h python3 /home/user/es_dom/scripts/run_miplib_benchmark.py --worker-ours /home/user/enomoto_solver/.miplib_cache/$1.mps --time-limit $3 --threads 1 > $S/viol_$1_$2.log 2>&1
echo "== $1 $2: $(grep -oE 'least violated rows [0-9]+|SMT begin id=[0-9]+ parent=M |found true by [A-Za-z-]+|MIP: presolve: early FJ/Local-MIP \(1' $S/viol_$1_$2.log | sed -E 's/least violated rows //;s/SMT begin id=([0-9]+).*/[\1]/;s/early.*/|/;s/found true by/OK/' | tr '\n' ' ')"; }
for k in 2 3 4 5 10 13 20 22 25 28; do v 10teams $k 300; done; for k in 1 2 8; do v swath1 $k 300; done
