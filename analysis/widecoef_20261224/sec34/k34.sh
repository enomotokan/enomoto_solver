# 1 列目 = 元の版、2 列目 = 直した版: check_default・smallcoef・fuzz・広い係数 (秒は比べない)。k34.sh 元 直し 札
S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; F=$R/analysis/highsfix_20261211/fuzz_smallcoef.py; A=$1; B=$2; N=$3
for L in $A $B; do echo "check_default $L"; (cd $R; PYTHONPATH=$S/$L/python python3 analysis/protoscreen_20261124/check_default.py 2>&1 | tail -8); done
for t in 1 4; do for L in $A $B; do D=$S/bf/k${N}_${t}_$L; mkdir -p $D; seq 0 100 $((t==1?5900:1900)) | xargs -P $((4/t)) -I{} sh -c "PYTHONPATH=$S/$L/python ENOMOTO_MIP_THREADS=$t timeout 240 python3 $F 100 {} 20 > $D/{}.txt 2>/dev/null || echo 途中 $t $L {}"; grep -hE "^(BAD|UNSOLVED)" $D/*.txt | awk '{print $1,$2}' | sort -k2n > $D.lst; done; echo "smallcoef ${t}T"; diff $S/bf/k${N}_${t}_$A.lst $S/bf/k${N}_${t}_$B.lst; wc -l $S/bf/k${N}_${t}_*.lst; done
for t in 1 4; do python3 $S/bf/ff_m.py $t 300 $B $((t==1?4:1)) > $S/bf/ffk${N}_$t.txt 2>&1; echo "fuzz ${t}T"; grep -c "| bad 0 of" $S/bf/ffk${N}_$t.txt; grep -h "| " $S/bf/ffk${N}_$t.txt | grep -v "| bad 0 of"; done
for L in $A $B; do LIB=$S/$L ENOMOTO_MIP_PACKALNS=0 bash $S/fa/run.sh k${N}w_$L 0 8000 1 2; LIB=$S/$L ENOMOTO_MIP_PACKALNS=0 bash $S/fa/run.sh k${N}e_$L 0 4000 1 2 WIDE_EQ=all; done
for k in w e; do echo "広い係数 $k"; diff <(cat $S/fa/k${N}${k}_${A}_*.txt | grep ^seed | sort -k2n) <(cat $S/fa/k${N}${k}_${B}_*.txt | grep ^seed | sort -k2n); cat $S/fa/k${N}${k}_${B}_*.txt | grep -c ^seed; done
echo end
