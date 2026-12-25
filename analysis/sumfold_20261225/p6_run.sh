#!/bin/bash
# P6 (子の根のカットを元の問題に戻す) の 1 問: p6_run.sh パッケージの置き場 元の MPS の置き場 作業の置き場 問題名 形 合計の秒 "種 ..." [解.sol.gz]
#   形: o = 前処理の前で畳む (.o/.of)、p = 前処理の後で畳む (.p/.pf)。種 0 は既定 (札なし)。1T・直列で動かすこと
#   順: 書き出し → 子の根 (ノード 1、縮小なし・平行列の併合なし) → 戻した行を足した MPS → (解があれば) 代入 → 種ごとに「そのまま」「戻した行あり」を続けて (種ごとに順を入れ替える)
#   秒: 戻した行ありの上限 = 合計 − 子の最後のカットの回が終わった秒 − 1 (畳む・戻す分)。子の LP の後の根の終わりの処理は数えない
# 出力 (作業の置き場): d/問題.{o,of,p,pf}.mps・.map・.cnt、d/問題.P-形.mps (戻した行は最後に並ぶ)、問題.形.child.log・.pull (1 行の JSON)・.check (同)、
#   問題.形.{base,plus}.s種.log (最後の行が JSON)、res.jsonl (1 走 1 行)
R=$(cd "$(dirname "$0")" && pwd); pkg=$1; mb=$2; w=$3; n=$4; b=$5; T=$6; seeds=$7; sol=$8; D=$w/d; mkdir -p $D; export OPENBLAS_NUM_THREADS=1; cd /
ND=$(python3 -B -c "import sys; sys.argv=['x']; sys.path.insert(0,'$R'); import timeline; print(' '.join(f'{k}={v}' for k,v in timeline.ND.items()))") || exit 1
bash $R/dump.sh $pkg $mb $D $n; [ -e $D/$n.${b}f.map ] || { echo "$n $b: 畳めない"; exit; }
q=$w/$n.$b; c=$w/$n.$b.cut; rm -rf $c; mkdir -p $c
env PYTHONPATH=$pkg $ND ENOMOTO_MIP_DEBUG_NO_OWN_CUTOFF=1 ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_RESTART_DROP_FIXED=0 ENOMOTO_DISABLE_PARALLELCOLS=1 ENOMOTO_MIP_FOLD=0 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_DEBUG_DUMP_CUT_LP=$c python3 $R/bounds.py --one $D/$n.${b}f.mps $T 1 > $q.child.log 2>&1
f=$(ls -t $c/*Optimal.mps 2>/dev/null | head -1); [ -n "$f" ] || { echo "$n $b: 子のカットの LP がない"; exit; }
P=$D/$n.P-$b.mps; timeout 1800 python3 -B $R/pullback.py $D/$n.$b.mps $D/$n.${b}f.mps $D/$n.${b}f.map $f $P > $q.pull 2>&1 || { echo "$n $b: 戻しに失敗"; tail -2 $q.pull; exit; }
find $c -type f ! -path "$f" -delete
# 保証: 戻した後の LP の値 >= 子の最後のカットの回の値 (ログの obj)。.pull の child_lp_dumped は子の前処理が動かした定数項を知らないのでずれることがある
grep -hE "MIP: cut round [0-9]+: [0-9]+ cuts \(of" $q.child.log | tail -1 | python3 -c "
import json,re,sys; z=float(re.search(r'obj ([-+0-9.e]+)', sys.stdin.read())[1]); v=json.loads(open('$q.pull').read().splitlines()[-1])['orig_plus'][0]
print('$n $b 保証', 'OK' if v >= z - 1e-6 * (1 + abs(z)) else 'NG', '子', z, '戻した後', v)"
if [ -n "$sol" ]; then python3 -B $R/check_sol.py $mb/$n.mps.gz $sol $D/$n.$b.mps $P > $q.check 2>&1; cat $q.check; fi
cs=$(grep -E "MIP: cut round [0-9]+: [0-9]+ cuts \(of" $q.child.log | tail -1 | sed -E 's/.*\(([0-9]+)\.[0-9]+s\)$/\1/'); cs=${cs:-0}
one() { # 腕 MPS 上限 種
  local e=(env PYTHONPATH=$pkg ENOMOTO_MIP_LOG=1); [ $4 != 0 ] && e+=(ENOMOTO_T_MIP_SEED=$4)
  "${e[@]}" python3 $R/bounds.py --one $2 $3 0 > $q.$1.s$4.log 2>&1
  python3 -c "import json,sys; l=[x for x in open(sys.argv[1]) if x.startswith('{')]; r=json.loads(l[-1]) if l else dict(status='crash'); print(json.dumps(dict(n=sys.argv[2],form=sys.argv[3],arm=sys.argv[4],seed=int(sys.argv[5]),tl=float(sys.argv[6]),child=float(sys.argv[7]),**r)))" $q.$1.s$4.log $n $b $1 $4 $3 $cs >> $w/res.jsonl; }
k=0; for s in $seeds; do
  if [ $((k % 2)) = 0 ]; then one base $D/$n.$b.mps $T $s; one plus $P $((T-cs-1)) $s; else one plus $P $((T-cs-1)) $s; one base $D/$n.$b.mps $T $s; fi; k=$((k+1))
done
