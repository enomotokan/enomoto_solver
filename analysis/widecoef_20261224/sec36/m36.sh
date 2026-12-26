# 開発の枝の先端で、これまで誤った種を求解の種 (ENOMOTO_T_MIP_SEED) を振って 1T・4T で流す: m36.sh 版 出力 [環境変数=値…]
S=/tmp/claude-0/s/690987479085/scratchpad; L=$1 O=$2; shift 2; export PATH=$S/venv/bin:$PATH PYTHONPATH=$S/$L/python OPENBLAS_NUM_THREADS=1; : > $O
[ $# -gt 0 ] && export "$@"
for t in 1 4; do
 for q in "w1 804 100 -" "w1 804 100 ENOMOTO_MIP_PACKALNS=0" "w1 5832 30 -" "w1 5832 30 ENOMOTO_MIP_PACKALNS=0" "w1 5832 30 WIDE_EQ=all" "ff1 8804 30 -" "ff1 9629 30 -"; do set -- $q
  e=$4; [ "$e" = - ] && e=ZZ=1
  seq 0 $3 | xargs -P $((t==1?4:2)) -I{} env $e ENOMOTO_MIP_THREADS=$t ENOMOTO_T_MIP_SEED={} bash -c "echo \"$t $1 $2 $4 {} \$(timeout 60 python3 $S/bf/$1.py $2 2>/dev/null | grep ^ANS | cut -d' ' -f2,3)\"" >> $O
 done; done
