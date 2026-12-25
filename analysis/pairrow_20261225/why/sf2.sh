# 狭めた直し (SAMEC 既定で入) の確かめ: 旧版の roi5alpha10n8 の種 3・5 (直し入だけ) と、P58 1T 種 1〜3 の数え上げ (4 本並列、秒は比べない)
S=/tmp/claude-0/s/096189777443/scratchpad; R=/home/user/enomoto_solver
for s in 3 5; do ( unset ${!ENOMOTO_@}; export ENOMOTO_T_MIP_CUT_TIME_FRAC=0.5 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=$s OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/pkroi; cd /
 python3 $R/scripts/run_miplib_benchmark.py --worker-ours $R/.miplib_cache/roi5alpha10n8.mps --time-limit 300 --threads 1 2>$S/why/sf/roi2_s$s.log | tail -1 | cut -c1-140; grep SUBFIX $S/why/sf/roi2_s$s.log | cut -c1-230 | head -4 ) & done; wait
sed -e 's#p58fire.jsonl#p58fire2.jsonl#' -e 's#/pksfn#/pksf2#' -e 's#sflog#sflog2#g' $S/why/p58fire.py > $S/why/p58fire2.py
for s in 1 2 3; do python3 $S/why/p58fire2.py $s; done
wc -l < $S/why/p58fire2.jsonl; grep -v '"fire": 0' $S/why/p58fire2.jsonl; grep -c crash $S/why/p58fire2.jsonl
