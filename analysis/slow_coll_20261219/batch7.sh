#!/bin/bash
# gaula.md 8 節: カットの出どころ (CUTORIGIN) と、(i) 行として残る・(ii) 前処理などのやり直しの切り分け (TCUTPIN)。1T、900 秒、版は本の作業木 (main)
D=$(dirname "$(readlink -f "$0")")
export TL=900
# 0.2.1 と同じく 3 回再スタートする形 (NODEROWS_ADAPT=0・g なし) の持ち越しの内訳
SEEDS=3 bash $D/series.sh main ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_TREEEFF=rpsh ENOMOTO_MIP_CUTORIGIN=1
# (i): 同じ形で、再スタートの代わりに効いているカットを固める
bash $D/series.sh main ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_TREEEFF=rpsh ENOMOTO_MIP_TCUTPIN=1 ENOMOTO_MIP_CUTORIGIN=1
bash $D/series.sh main ENOMOTO_MIP_TREEEFF=rpsh ENOMOTO_MIP_TCUTPIN=1 ENOMOTO_MIP_CUTORIGIN=1
# TRGCUT の種 1 の測り直し (前の回は cargo check と重なった)。CUTORIGIN は道筋を変えない
SEEDS=1 bash $D/series.sh main ENOMOTO_MIP_TRGCUT=1 ENOMOTO_MIP_CUTORIGIN=1
