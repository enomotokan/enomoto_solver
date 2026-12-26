S=/tmp/claude-0/s/096189777443/scratchpad; R=/home/user/enomoto_solver
python3 $S/ae58.py
cd /home/user/es_ex9n; CARGO_PROFILE_RELEASE_DEBUG_ASSERTIONS=true cargo build --release --target-dir $S/tgt_da 2>&1 | grep -E '^error|Finished'
rm -rf $S/pkda; cp -r $S/pkae2 $S/pkda; cp $S/tgt_da/release/lib_core.so $S/pkda/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
for a in "1 150 pkda" "4 60 pkda" "1 151 pkae2" "4 61 pkae2"; do echo "== fuzz $a"; python3 $R/analysis/pairrow_20261225/default_on/fuzz_def.py $a | cut -c1-190 | grep -oE '^mip[a-z_0-9]+|rc=[^ ]+|bad [0-9]+ of [0-9]+|panick.*' | paste -sd' ' | sed 's/mip_/\nmip_/g'; done
for t in 1 4; do for k in 0 1000; do OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/pkda python3 $R/scripts/mip_fuzz_pairrow.py 300 $((50000+k)) 2>&1 | tail -1; done; done
echo "== check_default"; PYTHONPATH=$S/pkae2 python3 $R/analysis/protoscreen_20261124/check_default.py 2>&1 | tail -3
echo 終わり
