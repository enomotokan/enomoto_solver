# 直し入りの先端の確かめ: ビルド → roi5alpha10n8 (旧版 + 直し) → check_default → fuzz 1T・4T
set -o pipefail; S=/tmp/claude-0/s/096189777443/scratchpad; R=/home/user/enomoto_solver; cd $R
cargo build --release 2>&1 | grep -E '^error|Finished' || exit 1
rm -rf $S/pkfin; mkdir $S/pkfin; cp -r python/enomoto_solver $S/pkfin/; cp target/release/lib_core.so $S/pkfin/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
bash $S/why/roi2.sh
export PYTHONPATH=$S/pkfin OPENBLAS_NUM_THREADS=1
echo "== check_default"; python3 $R/analysis/protoscreen_20261124/check_default.py 2>&1 | tail -8
for a in "1 150" "4 60"; do echo "== fuzz $a"; python3 $R/analysis/pairrow_20261225/default_on/fuzz_def.py $a pkfin | tee $S/why/fz_${a% *}.txt | cut -c1-200; done
echo 終わり
