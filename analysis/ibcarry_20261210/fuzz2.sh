#!/bin/bash
# IBCARRY の写しの fuzz (力を上げた版、リポジトリの根から: IC=1x bash analysis/ibcarry_20261210/fuzz2.sh)。knowstore の fuzz_knowmap.sh と同じ組・
# 同じ再スタートを早める設定に ENOMOTO_MIP_IBCARRY=${IC} と IBCARRY_LOG を足す。IC に x を含めると、子が作り直した含意を捨て持ち越した物だけを使う。
# 各組の後に、持ち越しの起きた再スタートの数と、1 本以上足した数も出す。ログは analysis/ibcarry_20261210/fuzz_logs/k_$IC/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
IC=${IC:-1x}
L=analysis/ibcarry_20261210/fuzz_logs/k_$IC; mkdir -p $L
SR="ENOMOTO_MIP_KNOWSCOPE=1 ENOMOTO_MIP_TREE_RESTART=force ENOMOTO_T_MIP_RESTART_FIRST_FAC=0 ENOMOTO_T_MIP_RESTART_FAC=0 ENOMOTO_T_MIP_TREE_RESTART_FIRST=20 ENOMOTO_T_MIP_TREE_RESTART_EVERY=10 ENOMOTO_T_MIP_TREE_RESTART_FIX_FRAC=0"
G="ENOMOTO_MIP_REL_GAP=1e-9"
run() {
  name=$1; shift
  echo "== $name: $*"; env ENOMOTO_MIP_IBCARRY=$IC ENOMOTO_MIP_IBCARRY_LOG=1 $SR "$@" > $L/$name.log 2>&1; echo "rc=$?"
  grep -E "^(bad|done|BAD|REFBAD)" $L/$name.log | tail -3
  echo "carry: restarts $(grep -c 'IBCARRY: restart' $L/$name.log), with bounds added $(grep 'IBCARRY: restart' $L/$name.log | grep -vc ': 0 implied')"
}
for t in ${THREADS:-1 4}; do
  run highs_t$t ENOMOTO_MIP_THREADS=$t $G python3 scripts/mip_fuzz_vs_highs.py 500 0
  run fc_t$t ENOMOTO_MIP_THREADS=$t $G python3 scripts/mip_fuzz_fixed_charge.py 300 0
  run bigm_t$t ENOMOTO_MIP_THREADS=$t $G python3 scripts/mip_fuzz_bigm.py 300 0
  run objint_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run slack_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run rcbig_t$t ENOMOTO_MIP_THREADS=$t $G python3 analysis/prelcg_20261206/fuzz_rcbig.py 500 0 big
  run clique_t$t ENOMOTO_MIP_THREADS=$t $G python3 scripts/mip_fuzz_clique.py 300 0
  run mcf_t$t ENOMOTO_MIP_THREADS=$t $G python3 scripts/mip_fuzz_mcf.py 200 0
  run symrestart_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/knowstore_20261208/fuzz_symrestart.py 200 0
  run domcol_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0
done
echo all-done
