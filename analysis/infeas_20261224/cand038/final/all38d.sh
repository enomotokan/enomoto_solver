S=/tmp/claude-0/s/879952414304/scratchpad; O=$S/o38d; export OPENBLAS_NUM_THREADS=1
(cd $S/r37; PYTHONPATH=$S/v38d/python python3 -m pytest -q tests/test_model.py tests/test_logic.py tests/test_seed.py 2>&1 | tail -1)
bash $S/fz38d.sh; cat $O/sum.txt
for t in 1 4; do echo "fuzzall ${t}T 誤り 0 $(grep -ac 'bad 0' $O/all_$t.txt) 誤りか異常 $(grep -aEc 'bad [1-9]|rc=[1-9]' $O/all_$t.txt)"; done
export PYTHONPATH=$S/v38d/python; cd $S/r36w
for t in 1 4; do for k in 0 1500; do python3 fuzz_expr.py $k $((k+1500)) $t & done; wait; done
python3 $S/r37/scripts/mip_fuzz_tailbits.py 0 5000 1 & python3 $S/r37/scripts/mip_fuzz_tailbits.py 5000 7000 4 & wait
cd /home/user/es_mg
for t in 1 4; do for f in roundoff:3000 unitcoef:1500 timelimit:200; do s=scripts/mip_fuzz_${f%:*}.py; [ -f $s ] || s=$(git ls-files | grep "fuzz_${f%:*}.py" | head -1); [ -n "$s" ] && echo "$s ${t}T $(ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 $s ${f#*:} 0 2>/dev/null | tail -1 | cut -c1-160)"; done; done
# 確かめが間に合わない道 (診断) を 4T で通す
sed 's#ENOMOTO_MIP_REL_GAP="1e-9"#ENOMOTO_MIP_REL_GAP="1e-9", ENOMOTO_T_MIP_CHK_DL="2"#' $O/fuzzall.py > $O/fuzzall2.py; cmp -s $O/fuzzall.py $O/fuzzall2.py && echo SED_FAIL
env -u ENOMOTO_MIP_REL_GAP python3 $O/fuzzall2.py 4 300 > $O/chk2_4.txt 2>&1; echo "CHK_DL=2 4T 誤り 0 $(grep -ac 'bad 0' $O/chk2_4.txt) 誤りか異常 $(grep -aEc 'bad [1-9]|rc=[1-9]' $O/chk2_4.txt)"
for a in auto simplex ipm_crossover interior; do echo "lp $a $(python3 scripts/lp_fuzz_vs_highs.py 1000 $a 2>/dev/null | grep -a ^bad | cut -c1-160)" & done; wait
cd /home/user/es_mg; unset ENOMOTO_MIP_REL_GAP
for t in 1 4; do for k in 0 1; do ENOMOTO_MIP_THREADS=$t python3 $S/fuzz_frac.py 5000 $((k*5000)) > $O/frac_${t}_$k.txt 2>&1 & done; wait; for k in 0 1; do echo "frac ${t}T $k $(grep '^done' $O/frac_${t}_$k.txt)"; done; done
export ENOMOTO_MIP_REL_GAP=1e-9
for k in 0 1 2; do ENOMOTO_MIP_THREADS=1 python3 scripts/lp_fuzz_wide.py 1200 $((400+k*1200)) mip > $O/w_$k.txt 2>&1 & done; wait
ENOMOTO_MIP_THREADS=1 WIDE_EQ=all python3 scripts/lp_fuzz_wide.py 1000 5300 mip > $O/w_e.txt 2>&1 & python3 scripts/lp_fuzz_wide.py 5000 0 lp > $O/w_lp.txt 2>&1 & wait
for v in v37b v38d; do PYTHONPATH=$S/$v/python ENOMOTO_MIP_THREADS=4 python3 scripts/lp_fuzz_wide.py 2000 0 mip > $O/w_4$v.txt 2>&1 & done; wait
for k in 0 1 2 e lp 4v37b 4v38d; do echo "wide $k $(tail -1 $O/w_$k.txt | cut -c1-120) 種 $(grep -a '^seed' $O/w_$k.txt | awk '{print $2}' | tr '\n' ' ')"; done
unset ENOMOTO_MIP_REL_GAP
for t in 1 4; do for f in mip_fuzz_components mip_fuzz_vs_highs mip_fuzz_implint; do rm -f $O/gb.jsonl; echo "gapbound $f ${t}T $(ENOMOTO_MIP_THREADS=$t python3 analysis/polishroot_20261224/fuzz_gapbound.py $f 200 $O/gb.jsonl 2>&1 | tail -1 | cut -c1-200)"; done; done
export ENOMOTO_MIP_REL_GAP=1e-9; echo "1346 4T 誤り $(for i in $(seq 60); do ENOMOTO_MIP_THREADS=4 python3 scripts/lp_fuzz_wide.py 1 1346 mip 2>/dev/null | grep -a '^seed'; done | wc -l)/60"
echo D_END
