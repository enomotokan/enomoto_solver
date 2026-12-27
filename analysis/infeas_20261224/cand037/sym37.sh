S=/tmp/claude-0/s/879952414304/scratchpad; W=/home/user/enomoto_solver; export OPENBLAS_NUM_THREADS=1
run(){ v=$1; p=$2; t=$3; tl=$4; shift 4; (cd /; a=$(date +%s.%N); r=$(env "$@" PYTHONPATH=$S/$v/python ENOMOTO_MIP_THREADS=$t ENOMOTO_T_MIP_SEED=1 python3 $S/hb4/scripts/run_miplib_benchmark.py --worker-ours $W/.miplib_cache/$p.mps --time-limit $tl --threads $t 2>/dev/null | grep '^{' | tail -1 | python3 -c 'import json,sys;d=json.loads(sys.stdin.read() or "{}");print({k:d.get(k) for k in("status","objective","bound","time")})'); echo "$p ${t}T 上限$tl $v $* $r"); }
for v in v36b v37a; do run $v snp-02-004-104 4 300 A=1; for k in 1 2; do run $v neos-3555904-turama 4 40 A=1; run $v savsched1 4 20 A=1; run $v neos-3555904-turama 4 20 A=1; done; done
echo TIME_END
cd /; for t in 1 4; do for s in 37 30 130 35; do for v in v36b v37a; do echo "unb $s ${t}T $v $(PYTHONPATH=$S/$v/python python3 $S/mem1.py $t $s)"; done; done; done
echo MEM_END
