S=/tmp/claude-0/s/879952414304/scratchpad; O=$S/o35; export OPENBLAS_NUM_THREADS=1
bash $S/fz35.sh; cat $O/sum.txt
cd /home/user/es_mg
# 分母のある係数 1 万問: 0.3.3 と候補
for t in 1 4; do for v in v34 v35f; do for k in 0 1; do ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/$v/python python3 $S/fuzz_frac.py 5000 $((k*5000)) > $O/frac_${v}_${t}_$k.txt 2>&1 & done; wait; for k in 0 1; do echo "frac $v ${t}T $k $(grep '^done' $O/frac_${v}_${t}_$k.txt)"; done; done; done
# 広い係数 (0.3.3 の候補のときと同じ種)
export ENOMOTO_MIP_REL_GAP=1e-9 PYTHONPATH=$S/v35f/python
for k in 0 1 2; do ENOMOTO_MIP_THREADS=1 python3 scripts/lp_fuzz_wide.py 1200 $((400+k*1200)) mip > $O/w_$k.txt 2>&1 & done; wait
ENOMOTO_MIP_THREADS=1 WIDE_EQ=all python3 scripts/lp_fuzz_wide.py 1000 5300 mip > $O/w_e.txt 2>&1 & python3 scripts/lp_fuzz_wide.py 5000 0 lp > $O/w_lp.txt 2>&1 & wait
ENOMOTO_MIP_THREADS=4 python3 scripts/lp_fuzz_wide.py 600 400 mip > $O/w_4.txt 2>&1
for k in 0 1 2 e lp 4; do echo "wide $k $(tail -1 $O/w_$k.txt | cut -c1-120) 種 $(grep -a '^seed' $O/w_$k.txt | awk '{print $2}' | tr '\n' ' ')"; done
unset ENOMOTO_MIP_REL_GAP
for t in 1 4; do for f in mip_fuzz_components mip_fuzz_vs_highs mip_fuzz_implint; do rm -f $O/gb_${f}_$t.jsonl; echo "gapbound $f ${t}T $(ENOMOTO_MIP_THREADS=$t python3 analysis/polishroot_20261224/fuzz_gapbound.py $f 200 $O/gb_${f}_$t.jsonl 2>&1 | tail -1 | cut -c1-200)"; done; done
echo K34A_END
