# 開発の枝の先端 (libt) の残りの誤答を広く数える: 広い係数・WIDE_EQ=all・分母のある問題・smallcoef (秒は比べない)
S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; L=libt
F=$R/analysis/highsfix_20261211/fuzz_smallcoef.py; G=$R/analysis/infeas_20261224/fuzz_frac.py
LIB=$S/$L bash $S/fa/run.sh t36w1 0 8000 1 3; LIB=$S/$L bash $S/fa/run.sh t36e1 0 8000 1 3 WIDE_EQ=all; LIB=$S/$L bash $S/fa/run.sh t36w4 0 2000 4 1; LIB=$S/$L bash $S/fa/run.sh t36e4 0 2000 4 1 WIDE_EQ=all
for k in w1 e1 w4 e4; do echo "== $k"; cat $S/fa/t36${k}_*.txt | grep ^seed | sort -k2n; done
for t in 1 4; do D=$S/bf/t36s_$t; mkdir -p $D; seq 0 100 $((t==1?5900:1900)) | xargs -P $((4/t)) -I{} sh -c "PYTHONPATH=$S/$L/python ENOMOTO_MIP_THREADS=$t timeout 300 python3 $F 100 {} 20 > $D/{}.txt 2>/dev/null || echo 途中 $t {}"; echo "== smallcoef ${t}T"; grep -hE "^(BAD|UNSOLVED)" $D/*.txt | sort -k2n; done
for t in 1 4; do echo "== 分母 ${t}T"; seq 0 500 $((t==1?9500:4500)) | xargs -P $((4/t)) -I{} sh -c "PYTHONPATH=$S/$L/python ENOMOTO_MIP_THREADS=$t python3 $G 500 {} 2>/dev/null | grep -aE '^(INFEASIBLE|WORSE|done)'"; done
echo end
