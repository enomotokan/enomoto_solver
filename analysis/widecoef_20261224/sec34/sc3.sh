# smallcoef 1T 種 0〜5999・4T 種 0〜1999 と広い係数を、同じ版 (libz) で ENOMOTO_T_MIP_INT_ROWERR=1 と 3 で比べる
S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; F=$R/analysis/highsfix_20261211/fuzz_smallcoef.py
until grep -q "^end" $S/bf/k34d.txt; do sleep 10; done
for t in 1 4; do for v in 1 3; do D=$S/bf/sc3_${t}_$v; mkdir -p $D; seq 0 100 $((t==1?5900:1900)) | xargs -P $((4/t)) -I{} sh -c "ENOMOTO_T_MIP_INT_ROWERR=$v PYTHONPATH=$S/libz/python ENOMOTO_MIP_THREADS=$t timeout 240 python3 $F 100 {} 20 > $D/{}.txt 2>/dev/null || echo 途中 $t $v {}"; grep -hE "^(BAD|UNSOLVED)" $D/*.txt | awk '{print $1,$2}' | sort -k2n > $D.lst; done; echo "smallcoef ${t}T"; diff $S/bf/sc3_${t}_1.lst $S/bf/sc3_${t}_3.lst; done
for v in 1 3; do export ENOMOTO_T_MIP_INT_ROWERR=$v; LIB=$S/libz ENOMOTO_MIP_PACKALNS=0 bash $S/fa/run.sh s3w_$v 0 8000 1 2; LIB=$S/libz ENOMOTO_MIP_PACKALNS=0 bash $S/fa/run.sh s3e_$v 0 4000 1 2 WIDE_EQ=all; done
for k in w e; do echo "広い係数 $k"; diff <(cat $S/fa/s3${k}_1_*.txt | grep ^seed | sort -k2n) <(cat $S/fa/s3${k}_3_*.txt | grep ^seed | sort -k2n); done
echo end
