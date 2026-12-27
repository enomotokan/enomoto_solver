S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; L=$S/libn; F=$R/analysis/highsfix_20261211/fuzz_smallcoef.py
for v in 1 2; do export ENOMOTO_T_MIP_NODEINF=$v
 for q in "4 1" "1 3"; do set -- $q; for e in Z=1 WIDE_EQ=all; do [ "$v$1" = 11 ] && continue; k=ni${v}_$1_${e#*=}; LIB=$L bash $S/fa/run.sh $k 0 8000 $1 $2 $e; echo "== $k"; cat $S/fa/${k}_*.txt | grep ^seed | sort -k2n; done; done
 [ $v = 2 ] && for t in 1 4; do D=$S/bf/ni_s$t; mkdir -p $D; seq 0 100 $((t==1?5900:1900)) | xargs -P $((4/t)) -I{} sh -c "PYTHONPATH=$L/python ENOMOTO_MIP_THREADS=$t timeout 300 python3 $F 100 {} 20 > $D/{}.txt 2>/dev/null || echo 途中 $t {}"; echo "== smallcoef ${t}T"; grep -hE "^(BAD|UNSOLVED)" $D/*.txt | sort -k2n; done
done
unset ENOMOTO_T_MIP_NODEINF; python3 $S/bf/path_ni.py > $S/bf/path_ni.txt 2>&1; echo end
