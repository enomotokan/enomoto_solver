S=/tmp/claude-0/s/690987479085/scratchpad; cd $S/wtq
for q in "1 " "4 mip::" "4 lpcheck"; do set -- $q; echo "== $1T $2"; OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=$1 LD_LIBRARY_PATH=/usr/local/lib nice cargo test --release --config 'target.x86_64-unknown-linux-gnu.rustflags=["-C","link-arg=-L/usr/local/lib","-C","link-arg=-lpython3.13"]' --lib $2 2>&1 | grep -aE "^test result|FAILED|panicked|^error"; done
PYTHONPATH=$S/libW/python $S/venv/bin/python3 /tmp/claude-0/s/690987479085/scratchpad/wtq/analysis/protoscreen_20261124/check_default.py 2>&1 | tail -3; echo end
