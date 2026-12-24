set -e
W=/home/user/es_vb1214; O=/home/user/gapnow_vb/v1214; mkdir -p $O; cd $W
cargo build --release > $O/build.log 2>&1
S=target/release/lib_core.so; ls -l $S
cp $S python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
M=/home/user/enomoto_solver/.miplib_cache/neos-4763324-toguru.mps; [ -e $M ] || { M=$O/toguru.mps.gz; curl -sSf -o $M https://miplib.zib.de/WebData/instances/neos-4763324-toguru.mps.gz; }
echo "what toguru v1214" > /home/user/enomoto_solver/.git/measuring; trap 'rm -f /home/user/enomoto_solver/.git/measuring' EXIT
for a in 0 1; do
 e="ENOMOTO_X=0"; [ $a = 1 ] && e="ENOMOTO_MIP_VB_ROWIMPL=1"
 (cd /; env $e OPENBLAS_NUM_THREADS=1 PYTHONPATH=$W/python ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_SEPSTAT=1 ENOMOTO_MIP_NODE_LIMIT=1 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $M --time-limit 300 --threads 1 > $O/row$a.out 2> $O/row$a.err); tail -c 600 $O/row$a.out
done
