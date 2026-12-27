# 段ごとの秒: 1 本ずつ直列、1T、打ち切り値なし、700 秒。HiGHS は base (hs_)、当方は既定 (ser)。使い方: bash serial.sh <版> <hrun>
cd "$(dirname "$0")"; export OPENBLAS_NUM_THREADS=1
for p in unitcal_7 tr12-30; do for s in 1 2; do
  python3 run.py $1 $p 1 $s 700 ours ser
  L=logs/hs_${p}_s$s.log; [ -e $L.gz ] || { HIGHS_TREEDIAG=1 $2 ../../.miplib_cache/$p.mps random_seed=$s time_limit=700 mip_rel_gap=0 > $L 2>&1; gzip -f $L; }
done; done
