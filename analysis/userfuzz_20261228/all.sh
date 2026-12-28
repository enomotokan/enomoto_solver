# 本走り: bash all.sh 名前 スレッド 並べ替え 始め 数 [並列]。highs と 6 腕を解き、判定を $UF/<名前>.txt に出す
S=/tmp/claude-0/s/531903760888/scratchpad; U=$S/uf; cd /home/user/enomoto_solver/analysis/userfuzz_20261228; n=$1 t=$2 p=$3; L=
for a in highs r038 tip1 tip r038p tip1p tipp; do python3 -B run.py $a $([ $a = highs ] && echo 1 || echo $t) $p $4 $5 $U/${n}_$a.jsonl ${6:-4}; L="$L $a=$U/${n}_$a.jsonl"; done
python3 -B judge.py $p $L --enum=0.05 --list=60 > $U/$n.txt 2>&1; touch $U/$n.done
