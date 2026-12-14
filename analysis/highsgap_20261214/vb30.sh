#!/bin/bash
# highsgap 1 位・5 位の根の比べ (HEAD5 の依頼 2026-12-14): cutgap の 30 問を 1T・ノード 1・300 秒で、腕ごとに cutgap の run.py で回す。
# vb30.sh <腕,...> (def / def2 / def3 / rowimpl / vbimpl / intvub / si / lzp / cis / def4 / thr / tsl / def5)。結果は analysis/highsgap_20261214/res_vb30_<腕>.jsonl
D=$(cd "$(dirname "$0")" && pwd); WT=$(cd "$D/../.." && pwd)
P=mik-250-20-75-4,n3div36,p200x1188c,dano3_5,neos17,germanrr,uccase9,neos-2746589-doon,neos-5195221-niemur,bab2,netdiversion,supportcase40,physiciansched3-3,leo1,leo2,buildingenergy,neos-4413714-turia,radiationm40-10-02,nexp-150-20-8-5,neos-4763324-toguru,net12,irp,comp07-2idx,qap10,nursesched-sprint02,neos-848589,thor50dday,radiationm18-12-05,assign1-5-8,sing326
for a in ${1//,/ }; do
  case $a in
    def|def2) E= ;;
    si) E=ENOMOTO_MIP_STRENGTHEN_INEQ=1 ;;
    lzp) E=ENOMOTO_MIP_LAZYPROBE=1 ;;
    cis) E=ENOMOTO_MIP_CUTINTSCALE=1 ;;
    thr) E=ENOMOTO_MIP_TAB_HIGHS_RULES=1 ;;
    tsl) E=ENOMOTO_MIP_TAB_SLACK=1 ;;
    def5) E= ;;
    def4) E= ;;
    def3) E= ;;
    rowimpl) E=ENOMOTO_MIP_VB_ROWIMPL=1 ;;
    vbimpl) E=ENOMOTO_MIP_VB_IMPL=1 ;;
    intvub) E=ENOMOTO_MIP_INTVUB_ALL=1 ;;
    *) echo "腕 $a は知らない"; exit 1 ;;
  esac
  SG_ARMS=ours SG_TAG=vb_$a SG_ENV=$E python "$WT/analysis/cutgap_20261213/run.py" "$D/res_vb30_$a.jsonl" $P
done
