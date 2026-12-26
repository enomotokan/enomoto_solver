# 計装した HiGHS (1.16.1、道筋は元と同じ) で、双対証明から作るカット (generateConflict) と木の分離を切る。ノード数だけを見る (3 本並べて回すので秒は使えない)
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1; M=/home/user/enomoto_solver/.miplib_cache/supportcase33_hpre.mps
one() { s=$1; for a in base nogen nosep nogen_nosep; do e=X=1; o=; case $a in *nogen*) e=HIGHS_NO_GENCONF=1;; esac; case $a in *nosep*) o=mip_allow_cut_separation_at_nodes=false;; esac
  env $e HIGHS_PATH_LOG=1 $S/hdrv/hrun $M random_seed=$s time_limit=1500 $o > $S/h14_${a}_$s.out 2> $S/h14_${a}_$s.err; echo "$a $s $(tail -1 $S/h14_${a}_$s.out)"; done; }
for s in 1 2 3; do one $s & done; wait
