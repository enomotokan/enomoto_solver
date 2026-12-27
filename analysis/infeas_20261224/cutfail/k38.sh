S=/tmp/claude-0/s/879952414304/scratchpad; export OPENBLAS_NUM_THREADS=1; cd $S/r38
CARGO_TARGET_DIR=/home/user/es_main/target cargo build --release --locked 2>&1 | grep -E "^error|Finished" -A5; [ -f /home/user/es_main/target/release/lib_core.so ] || exit 1
mkdir -p $S/v38 $S/o38; cp -r python $S/v38/; cp /home/user/es_main/target/release/lib_core.so $S/v38/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
W=/home/user/enomoto_solver; export PYTHONPATH=$S/v38/python
d(){ (cd /; env "$@" ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=4 python3 $S/hb4/scripts/run_miplib_benchmark.py --worker-ours $W/.miplib_cache/dell.mps --time-limit 60 --threads 4 2>$S/o38/dell.err | grep '^{' | tail -1 | grep -oE '"status": "[a-z_]*"' | tr '\n' ' '; grep -c "CUTFAIL_CHECK:" $S/o38/dell.err; grep "CUTFAIL_CHECK:" $S/o38/dell.err | tail -1); }
for s in 1 2 3 4 5 6 7 8 9 10 11 12; do for c in 0 1; do echo "dell OBJUB=kcno 種 $s CHECK=$c $(d ENOMOTO_MIP_OBJUB=kcno ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_CUTFAIL_CHECK=$c | tr '\n' ' ')"; done; done
for s in 1 2 3; do echo "dell 既定 種 $s CHECK=1 $(d ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_CUTFAIL_CHECK=1| tr '\n' ' ')"; done
echo DELL_END; cd /home/user/es_mg
python3 - <<'P'
S="/tmp/claude-0/s/879952414304/scratchpad"; s=open(S+"/o37b/fuzzall.py").read()
s=s.replace("/v37b/","/v38/").replace('ENOMOTO_MIP_REL_GAP="1e-9"','ENOMOTO_MIP_REL_GAP="1e-9", ENOMOTO_MIP_CUTFAIL_CHECK=os.environ["CF"]'); assert "CF" in s; open(S+"/o38/fuzzall.py","w").write(s)
P
for cf in t 1; do for t in 1 4; do CF=$cf python3 $S/o38/fuzzall.py $t 300 > $S/o38/all_${cf}_$t.txt 2>&1; echo "fuzzall CHECK=$cf ${t}T 誤り 0 $(grep -ac 'bad 0' $S/o38/all_${cf}_$t.txt)"; grep -aE 'bad [1-9]|rc=[1-9]' $S/o38/all_${cf}_$t.txt | cut -c1-200; done; done
export ENOMOTO_MIP_REL_GAP=1e-9; for t in 1 4; do for cf in 0 t 1; do ENOMOTO_MIP_CUTFAIL_CHECK=$cf ENOMOTO_MIP_THREADS=$t python3 scripts/lp_fuzz_wide.py 2000 0 mip > $S/o38/w_${cf}_$t.txt 2>/dev/null; echo "wide ${t}T CHECK=$cf $(tail -1 $S/o38/w_${cf}_$t.txt|cut -c1-90) 種 $(grep -a '^seed' $S/o38/w_${cf}_$t.txt | awk '{print $2}' | tr '\n' ' ')"; done; done
for t in 1 4; do for cf in 0 t 1; do ENOMOTO_MIP_CUTFAIL_CHECK=$cf ENOMOTO_MIP_THREADS=$t python3 analysis/highsfix_20261211/fuzz_smallcoef.py 2000 0 5 > $S/o38/s_${cf}_$t.txt 2>/dev/null; echo "smallcoef ${t}T CHECK=$cf $(tail -1 $S/o38/s_${cf}_$t.txt) 種 $(grep ^BAD $S/o38/s_${cf}_$t.txt | awk '{print $2}' | tr '\n' ' ') 結論なし $(grep ^UNSOLVED $S/o38/s_${cf}_$t.txt | awk '{print $2}' | tr '\n' ' ')"; done; done
echo K38_END
