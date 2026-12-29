cd /home/user/enomoto_solver; S=/tmp/claude-0/s/899974970690/scratchpad
while pgrep -f "es_base/target" >/dev/null; do sleep 5; done
cp -r /home/user/es_lc $S/basepy_tmp; rm -rf /home/user/es_base/python_run; mkdir -p /home/user/es_base/pyrun; mv $S/basepy_tmp /home/user/es_base/pyrun/python
cp /home/user/es_base/target/release/lib_core.so /home/user/es_base/pyrun/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
mkdir -p /home/user/es_lcw; ln -sfn /home/user/es_lc /home/user/es_lcw/python
md5sum /home/user/es_base/pyrun/python/enomoto_solver/*.so /home/user/es_lc/enomoto_solver/*.so
python3 analysis/slowsolved_20261229/preround/path.py /home/user/es_base/pyrun /home/user/es_lcw analysis/slowsolved_20261229/loopcut/path_off.jsonl 3 1 300 120 analysis/slowsolved_20261229/preround/p58.txt > $S/path.txt 2>&1
export PYTHONPATH=/home/user/es_lc OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOOPCUT=1 ENOMOTO_MIP_LOG=1
fz() { f=$1; n=$2; t=$3; ENOMOTO_MIP_THREADS=$t python3 scripts/mip_fuzz_$f.py $n 1000 2>&1 | grep -a -E "leave the loop true|the cut loop resumed|^bad|panick|^seed" > $S/fz_${f}_$t.txt; echo "$f ${t}T 切り上げ $(grep -a -c 'loop true' $S/fz_${f}_$t.txt) 続き $(grep -a -c resumed $S/fz_${f}_$t.txt) panic $(grep -a -c panick $S/fz_${f}_$t.txt) $(grep -a '^bad' $S/fz_${f}_$t.txt)"; }
export -f fz; export S
L="vs_highs fixed_charge objclq mcf clique binpack covclique genlazy"
echo $L | tr ' ' '\n' | xargs -P4 -I{} bash -c 'fz {} 1000 1'
echo $L | tr ' ' '\n' | xargs -P2 -I{} bash -c 'fz {} 300 4'
unset ENOMOTO_MIP_LOOPCUT ENOMOTO_MIP_LOG PYTHONPATH
echo VERIFY済み
