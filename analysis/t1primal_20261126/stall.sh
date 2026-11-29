#!/bin/sh
# 30n20b8 で止まる回の診断 (README 11 節): sh stall.sh 設定 種... (設定は def・tp・heurfp・heurfptp・tpnr = tp で木の中の再スタートなし、defg・tpg = TREEEFF の g つき)。
# 1 スレッド・600 秒・ENOMOTO_MIP_LOG=1 で回し、logs/stall_設定_s種.log.gz に残す (あれば飛ばす、途中から再開できる)。 TAG=12 で logs/stall12_設定_s種 (12 節、g のビルド)。
cd "$(dirname "$0")"
R=$(cd ../.. && pwd)
cfg=$1; shift
case $cfg in
  def) E="";;
  tp) E="ENOMOTO_MIP_T1PRIMAL=1";;
  heurfp) E="ENOMOTO_MIP_HEUR_ADAPT=1mkr ENOMOTO_MIP_FP_STAGE3_LS=a";;
  heurfptp) E="ENOMOTO_MIP_HEUR_ADAPT=1mkr ENOMOTO_MIP_FP_STAGE3_LS=a ENOMOTO_MIP_T1PRIMAL=1";;
  tpnr) E="ENOMOTO_MIP_T1PRIMAL=1 ENOMOTO_MIP_TREE_RESTART=0";;
  defg) E="ENOMOTO_MIP_TREEEFF=rpshg";;
  tpg) E="ENOMOTO_MIP_T1PRIMAL=1 ENOMOTO_MIP_TREEEFF=rpshg";;
  *) echo "設定 $cfg がない"; exit 1;;
esac
for s in "$@"; do
  f=logs/stall${TAG:-}_${cfg}_s$s.log
  [ -e $f.gz ] && continue
  env $(env | grep -o '^ENOMOTO_[A-Z0-9_]*' | sed 's/^/-u /') $E ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_LOG=1 \
    python "$R/scripts/run_miplib_benchmark.py" --worker-ours "$R/.miplib_cache/30n20b8.mps" --time-limit 600 --threads 1 > $f 2>&1
  echo "$cfg 種 $s: $(tail -1 $f | cut -c1-120)"
  gzip -f $f
done
echo 全部済み
