# supportcase33: 前処理後の式を入れ替えて解く (差が前処理の式か、その後の分岐・伝播かを分ける)。
#   _hpre = HiGHS の前処理の後の式、_opre = 当方の前処理の後の式 (成分分けなし)。どちらも .miplib_cache に置く (git には入れない)
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1
M=/home/user/enomoto_solver/.miplib_cache
while pgrep -f 'losers3_20261226/step7.sh$' >/dev/null; do sleep 5; done
python3 - $M <<'P'
import sys, highspy
m = sys.argv[1]; h = highspy.Highs(); h.readModel(m + "/supportcase33.mps"); print(h.presolve()); print(h.writePresolvedModel(m + "/supportcase33_hpre.mps"))
l = h.getPresolvedLp(); print("hpre", l.num_row_, l.num_col_, len(l.a_matrix_.value_))
P
env PYTHONPATH=$S/pkl ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=$M/supportcase33_opre.mps \
  python3 -u /home/user/enomoto_solver/scripts/run_miplib_benchmark.py --worker-ours $M/supportcase33.mps --time-limit 40 --threads 1 | tail -c 300
ls -l $M/supportcase33_*pre.mps
for s in 1 2 3; do for p in supportcase33_hpre supportcase33_opre; do
  python3 $D/run.py $S/pkl $p 1 $s 900 ours nosplit ENOMOTO_MIP_COMPSPLIT=0
  python3 $D/run.py $S/pkl $p 1 $s 900 highs
done; done
