S=/tmp/claude-0/s/879952414304/scratchpad; W=$S/w38; d=$S/v38d
bash $S/ct.sh $S/r37 | tee $S/ct38.log; grep -qE '^(4T: )?error' $S/ct38.log && { echo CT_ERROR; exit 1; }
cd $S/r37; CARGO_TARGET_DIR=/home/user/es_main/target cargo build --release --locked > $S/b38.log 2>&1 || { tail -5 $S/b38.log; echo BUILD_FAILED; exit 1; }
rm -rf $d; mkdir -p $d; cp -r python $d/; cp /home/user/es_main/target/release/lib_core.so $d/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; git rev-parse HEAD | tee $d/SRC
export OPENBLAS_NUM_THREADS=1; cd /
for t in "1 1" "4 20"; do for v in v37b v38d; do PYTHONPATH=$S/$v/python python3 $W/repro.py $t 2>/dev/null | grep -aE "^wide_mip" | sed "s/^/$v /"; PYTHONPATH=$S/$v/python python3 $W/rseed.py $t 2>/dev/null | grep -a "^RS" | sed "s/^/$v /"; done; done > $S/o38d/repro.txt; python3 $W/agg.py < $S/o38d/repro.txt; echo REPRO_END
for v in v37b v38d; do bash $S/wcmp.sh $v; done; echo F_END
