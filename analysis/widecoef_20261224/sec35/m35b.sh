# 0.3.4 (libm4) と 804・3749 + INT_ROWERR=3 の差分 (libk5) の確かめ
S=/tmp/claude-0/s/690987479085/scratchpad; cd $S/wtm
T(){ OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=$1 LD_LIBRARY_PATH=/usr/local/lib nice cargo test --release --config 'target.x86_64-unknown-linux-gnu.rustflags=["-C","link-arg=-L/usr/local/lib","-C","link-arg=-lpython3.13"]' --lib $2 2>&1 | grep -E "^test result|FAILED|failed|^error|panicked" | head -20; }
echo "cargo test 1T"; T 1; echo "cargo test 4T mip::"; T 4 mip::
bash $S/bf/k34.sh libm4 libk5 m5
