# 計測用の HiGHS (highs_treediag.patch) で部品を 1 つずつ切った木: tr12-30・unitcal_7、種 1・2。1T の走を 3 本並列に回すので、秒ではなくノード数で読む (上限 1000 秒)
# 使い方: bash hab.sh <hrun> <書き出し先> [腕の並び]。2 回目は nocutvb noprobvb row2tree row2root (変数上下限の元を切る・根か木だけで切る)。結果は hab.txt と logs/h_<腕>_<問題>_s<種>.log.gz。済みは飛ばす
H=$1; W=$2; cd "$(dirname "$0")"; export OPENBLAS_NUM_THREADS=1; M=$PWD/../../.miplib_cache; mkdir -p $W/dump
one() { a=$1; p=$2; s=$3; e=; o=
  case $a in base) e="HIGHS_ROOTLP_DUMP=$W/dump/${p}_s$s";; nosep) o=mip_allow_cut_separation_at_nodes=false;; vbrow2) e=HIGHS_VB_ROW2=1;; nolazy) e=HIGHS_NOLAZYPROBE=1;;
    offpath) e=HIGHS_TREE_OFF=path;; offtab) e=HIGHS_TREE_OFF=tab;; every4) e=HIGHS_TREESEP_EVERY=4;; norst) o=mip_allow_restart=false;; nocutvb) e=HIGHS_NOCUTVB=1;; noprobvb) e=HIGHS_NOPROBVB=1;; nocutprob) e='HIGHS_NOCUTVB=1 HIGHS_NOPROBVB=1';; nocutlazy) e='HIGHS_NOCUTVB=1 HIGHS_NOLAZYPROBE=1';; row2tree) e=HIGHS_VB_ROW2=tree;; row2root) e=HIGHS_VB_ROW2=root;; esac
  L=logs/h_${a}_${p}_s$s.log; grep -q "^$a $p $s " hab.txt 2>/dev/null && return
  env HIGHS_TREEDIAG=1 $e $H $M/$p.mps random_seed=$s time_limit=1000 mip_rel_gap=0 $o > $L 2>&1; r=$(grep ^RESULT $L); echo "$a $p $s $r" >> hab.txt; gzip -f $L; }
export -f one; export H W M
for a in ${3:-base nosep vbrow2 nolazy offpath offtab every4 norst}; do for p in tr12-30 unitcal_7; do for s in 1 2; do echo "$a $p $s"; done; done; done | xargs -P 3 -L 1 bash -c 'one $0 $1 $2'
echo 全部済み
