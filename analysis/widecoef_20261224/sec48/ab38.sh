# ab38.sh: 0.3.7 (libq) と 0.3.7 + 差分 (lib38) を、広い係数の fuzz 1T・4T で比べる
S=/tmp/claude-0/s/690987479085/scratchpad; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1
for r in "0 4000 1 4 Z=1" "0 4000 1 4 WIDE_EQ=all" "9055000 9058000 1 4 Z=1" "5000000 5003000 1 4 WIDE_EQ=all" "0 2000 4 1 Z=1" "9055000 9057000 4 1 Z=1"; do set -- $r
for v in libq lib38; do k=v${v}_$1_$3_${5#*=}; LIB=$S/$v bash $S/fa/run.sh $k $1 $2 $3 $4 $5; cat $S/fa/${k}_*.txt | grep ^seed | sort -k2n > $S/fa/L_$k.txt; done
echo "== $r 0.3.7 $(wc -l < $S/fa/L_vlibq_$1_$3_${5#*=}.txt) / +差分 $(wc -l < $S/fa/L_vlib38_$1_$3_${5#*=}.txt)"; diff $S/fa/L_vlibq_$1_$3_${5#*=}.txt $S/fa/L_vlib38_$1_$3_${5#*=}.txt; done; echo end
