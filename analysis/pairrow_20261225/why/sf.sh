# SUBFIX の繰り返しの確かめ: 段の行 (SFSTAGE) を出して、直しの切・入で 60〜300 秒
S=/tmp/claude-0/s/096189777443/scratchpad; R=/home/user/enomoto_solver; mkdir -p $S/why/sf
go(){ # 問題 種 PAIRROW 秒
 for c in 0 1; do ( unset ${!ENOMOTO_@}; [ $c = 1 ] && export ENOMOTO_MIP_SUBFIX_SAMEC=1
  export ENOMOTO_MIP_PAIRROW=$3 ENOMOTO_DEBUG_SUBFIX_STAGE=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=$2 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/pksf; cd /
  python3 $R/scripts/run_miplib_benchmark.py --worker-ours $R/.miplib_cache/$1.mps --time-limit $4 --threads 1 2>$S/why/sf/$1_s$2_p$3_c$c.log | tail -1 | cut -c1-200 ) & done; wait; }
go neos-1456979 12 1 300; go neos-1456979 6 0 300
