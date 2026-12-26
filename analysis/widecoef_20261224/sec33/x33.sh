S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; F=$R/analysis/highsfix_20261211/fuzz_smallcoef.py
(cd $R; PYTHONPATH=$S/libq/python python3 analysis/protoscreen_20261124/check_default.py 2>&1 | tail -3)
for t in 1 4; do for a in 0 1; do D=$S/bf/s8_${t}_$a; mkdir -p $D; seq 0 100 $((t==1?5900:1900)) | xargs -P $((4/t)) -I{} sh -c "PYTHONPATH=$S/libq/python ENOMOTO_MIP_THREADS=$t $( [ $a = 0 ] && echo ENOMOTO_T_CUT_RHS_NOISE=0 ENOMOTO_T_ROWERR_BOUNDROW=0) timeout 240 python3 $F 100 {} 20 > $D/{}.txt 2>/dev/null || echo 途中 $t $a {}"; grep -hE "^(BAD|UNSOLVED)" $D/*.txt | awk '{print $1,$2}' | sort -k2n > $D.lst; done; echo "smallcoef ${t}T"; diff $S/bf/s8_${t}_0.lst $S/bf/s8_${t}_1.lst; wc -l $S/bf/s8_${t}_*.lst; done
for t in 1 4; do python3 $S/bf/ff_m.py $t 300 libq $((t==1?4:1)) > $S/bf/ff33_$t.txt 2>&1; done; grep -h "| " $S/bf/ff33_*.txt | grep -v "| bad 0 of"
echo end
