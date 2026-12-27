# 当方の木の部品を入れ切りした木: tr12-30・unitcal_7、種 1・2、1T、打ち切り値 (最適値 + 1e-6 相対) つき。3 本並列なので秒ではなくノード数・下界で読む
# def 既定 / nsep 木の分離なし / vb 変数上下限を元の行とプロービングからも / ts 取り出したノードで毎回分離 / tsvb 両方 / hp HiGHS の前処理だけを通した式 (hpre.cpp) / hb 木に入る所の式 (根での固定・境界の締め・再スタートも入る) / hc それに HiGHS の根のカットを行として足した式 / hpvb・hbvb・hcvb・hctsvb その式で vb・tsvb (カットの行からも変数上下限を取る形になる)
# 使い方: bash oab.sh <版の置き場> <hab.sh の書き出し先> [腕の並び]
V=$1; W=$2; cd "$(dirname "$0")"; export OPENBLAS_NUM_THREADS=1; C=$PWD/../../.miplib_cache
for p in tr12-30 unitcal_7; do for s in 1 2; do cp -n $W/dump/${p}_s$s.base.mps $C/${p}_hb$s.mps; cp -n $W/dump/${p}_s$s.cuts.mps $C/${p}_hc$s.mps; done; done
one() { a=$1; p=$2; s=$3; q=$p; e=; VB="ENOMOTO_MIP_VB_IMPL=1 ENOMOTO_MIP_VB_ROWIMPL=1"; TS="ENOMOTO_T_MIP_TREE_SEP_RATE=0 ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC=0.3 ENOMOTO_T_MIP_TREE_SEP_LP_FRAC=1"
  [ $p = tr12-30 ] && c=130596.1306 || c=19635577.88
  case $a in nsep) e=ENOMOTO_MIP_NO_TREE_SEP=1;; vb) e=$VB;; ts) e=$TS;; tsvb) e="$TS $VB";; hb|hc) q=${p}_$a$s;; hp) q=${p}_hp;; hpvb) q=${p}_hp; e=$VB;; hbvb) q=${p}_hb$s; e=$VB;; hcvb) q=${p}_hc$s; e=$VB;; hctsvb) q=${p}_hc$s; e="$TS $VB";; esac
  python3 run.py $V $q 1 $s 900 ours $a ENOMOTO_MIP_CUTOFF=$c $e; }
export -f one; export V
for a in ${3:-def hc hb vb ts tsvb nsep}; do for p in tr12-30 unitcal_7; do for s in ${SEEDS:-1 2}; do echo "$a $p $s"; done; done; done | xargs -P 3 -L 1 bash -c 'one $0 $1 $2'
echo 全部済み
