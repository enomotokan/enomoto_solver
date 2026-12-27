S=/tmp/claude-0/s/879952414304/scratchpad
bash $S/ct.sh $S/r36 > $S/o36/ct.txt 2>&1; cat $S/o36/ct.txt
cd $S/r36; export CARGO_TARGET_DIR=/home/user/es_main/target; cargo build --release --locked 2>&1 | tail -1
mkdir -p $S/v36; cp -r $S/v35f/python $S/v36/; cp /home/user/es_main/target/release/lib_core.so $S/v36/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; git rev-parse HEAD > $S/v36/SRC
unset CARGO_TARGET_DIR
bash $S/k36a.sh
cd $S/r36w; export OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/v36/python
for k in 0 5000 10000 15000; do python3 $S/r36/scripts/mip_fuzz_tailbits.py $k $((k+5000)) 1 & done; wait
for k in 0 1; do python3 $S/r36/scripts/mip_fuzz_tailbits.py $((k*2500)) $((k*2500+2500)) 4 & python3 fuzz_tail2.py $((k*4000)) $((k*4000+4000)) 4 & wait; done
for t in 2 4; do ENOMOTO_FC_T=$t python3 $S/fuzz_comp4.py 700 1000 | tail -1; done
echo ALL36_END
