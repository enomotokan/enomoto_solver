S=/tmp/claude-0/s/879952414304/scratchpad; W=$S/w38; d=$S/v38e
bash $S/ct.sh $S/r37 | tee $S/ct38.log; grep -qE '^(4T: )?error' $S/ct38.log && { echo CT_ERROR; exit 1; }
cd $S/r37; CARGO_TARGET_DIR=/home/user/es_main/target cargo build --release --locked > $S/b38.log 2>&1 || { tail -5 $S/b38.log; echo BUILD_FAILED; exit 1; }
rm -rf $d; mkdir -p $d; cp -r python $d/; cp /home/user/es_main/target/release/lib_core.so $d/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; git rev-parse HEAD | tee $d/SRC
export OPENBLAS_NUM_THREADS=1; cd /

A(){ for t in "1 1" "4 20"; do for v in v38e; do PYTHONPATH=$S/$v/python python3 $W/repro.py $t 2>/dev/null | grep -aE "^wide_mip" | sed "s/^/$v /"; PYTHONPATH=$S/$v/python python3 $W/rseed.py $t 2>/dev/null | grep -a "^RS" | sed "s/^/$v /"; done; done > $S/o38e/repro.txt; bash $S/wcmp.sh v38e > $S/o38e/wcmp.txt 2>&1; echo A_END; }
B(){ bash $S/eq38.sh v38e > $S/o38e/eq.txt 2>&1; bash $S/all38e.sh > $S/o38e/all.txt 2>&1; echo B_END; }
A & B & wait; echo E_END
