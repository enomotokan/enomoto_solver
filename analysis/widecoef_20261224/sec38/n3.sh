S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; L=$S/libni; F=$R/analysis/highsfix_20261211/fuzz_smallcoef.py
export ENOMOTO_T_MIP_NODEINF=3
for q in "4 1" "1 3"; do set -- $q; for e in Z=1 WIDE_EQ=all; do k=nj3_$1_${e#*=}; LIB=$L bash $S/fa/run.sh $k 0 8000 $1 $2 $e; cat $S/fa/${k}_*.txt | grep ^seed | sort -k2n; done; done
for t in 1 4; do D=$S/bf/nj_s$t; mkdir -p $D; seq 0 100 $((t==1?5900:1900)) | xargs -P $((4/t)) -I{} sh -c "PYTHONPATH=$L/python ENOMOTO_MIP_THREADS=$t timeout 300 python3 $F 100 {} 20 > $D/{}.txt 2>/dev/null || echo 途中 $t {}"; echo "== smallcoef ${t}T"; grep -hE "^(BAD|UNSOLVED)" $D/*.txt | sort -k2n; done
unset ENOMOTO_T_MIP_NODEINF; export PYTHONPATH=$L/python TMPD=$S/bf/infd3; mkdir -p $TMPD
for t in 1 4; do seq 0 100 $((t==1?3900:1900)) | xargs -P $((t==1?4:2)) -I{} sh -c "ENOMOTO_MIP_THREADS=$t python3 $S/bf/infw3.py 100 {} 2>/dev/null | grep -a '^INF\|^done' > $TMPD/r${t}_{}.txt"; echo "inf $t 終わり $(date -u +%H:%M)"; done
echo end
