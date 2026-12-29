export S=/tmp/claude-0/s/762151938378/scratchpad PATH=/tmp/claude-0/s/762151938378/scratchpad/venv/bin:$PATH OPENBLAS_NUM_THREADS=1
one(){ PYTHONPATH=$S/$1/python ENOMOTO_MIP_THREADS=4 python3 /home/user/enomoto_solver/analysis/control30_20261228/fuzz_switch.py 10 $2 --wide >$S/hang/$1.$2.$3 2>&1 & p=$!
 for i in $(seq 90); do sleep 1; kill -0 $p 2>/dev/null || { rm -f $S/hang/$1.$2.$3; return; }; done
 for q in 1 2 3; do for t in /proc/$p/task/*; do echo "$(cat $t/comm) $(cut -d' ' -f3,14 $t/stat) $(cat $t/wchan 2>/dev/null)"; done; sleep 2; done > $S/hang/$1.$2.$3.st
 which gdb >/dev/null && gdb -p $p -batch -ex "thread apply all bt 25" > $S/hang/$1.$2.$3.bt 2>/dev/null
 echo "$1 $2 回 $3 止まり"; kill $p; }; export -f one; cd /
for r in $(seq 1 ${1:-14}); do for v in ${2:-libA lib39}; do for s in $(seq 60250 10 60490); do echo $v $s $r; done; done; done | xargs -P${3:-8} -L1 bash -c 'one "$@"' _
echo fin
