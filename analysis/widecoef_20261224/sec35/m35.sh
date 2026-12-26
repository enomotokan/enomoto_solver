# 0.3.4 (libm4) と 0.3.5 向けの差分 (libk4) の確かめ: cargo test、check_default・smallcoef・fuzz・広い係数
S=/tmp/claude-0/s/690987479085/scratchpad; cd $S/wtm
T(){ OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=$1 LD_LIBRARY_PATH=/usr/local/lib nice cargo test --release --config 'target.x86_64-unknown-linux-gnu.rustflags=["-C","link-arg=-L/usr/local/lib","-C","link-arg=-lpython3.13"]' --lib $2 2>&1 | grep -E "^test result|FAILED|failed|^error|panicked" | head -20; }
echo "cargo test 1T"; T 1; echo "cargo test 4T mip::"; T 4 mip::
bash $S/bf/k34.sh libm4 libk4 m4
