S=/tmp/claude-0/s/879952414304/scratchpad; export OPENBLAS_NUM_THREADS=1
cd /home/user/es_mg && CARGO_TARGET_DIR=/home/user/es_main/target cargo build --release --locked > $S/bdev.log 2>&1 || { tail -5 $S/bdev.log; echo BUILD_FAILED; exit 1; }
d=$S/vdev; rm -rf $d; mkdir -p $d; cp -r python $d/; cp /home/user/es_main/target/release/lib_core.so $d/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; git rev-parse HEAD | tee $d/SRC; cd /
O=$S/o38e; r(){ PYTHONPATH=$S/$1/python timeout 1200 env $4 python3 $S/w38/rseed.py 4 $3 $2 2>/dev/null | grep -a '^RS' | sed "s|^|$1/$4 |"; }
for i in $(seq 6); do for v in v37b v38e vdev; do r $v 9118676 100 A=1; done; done > $O/dev9118676.txt
for v in vdev; do r $v 9128028 100 A=1; r $v 9122310 100 A=1; done >> $O/dev9118676.txt
# 2 つ以上を同時に切る: 半分ずつ、CUT_RHS_NOISE と組、全部
P=ENOMOTO_T_
A="${P}ROWERR_BOUNDROW=0 ${P}ROWERR_LOGIC=0 ${P}ROWERR_SINGLE=0 ${P}MIP_INT_ROWERR=3"
B="${P}FORCEQ_SHIFT=0 ${P}OFFSET_AFFINE=0 ${P}UNITROW_SWAP=0 ${P}LCG_LEAF_OPEN=0 ${P}LINLEARN_DIV_TOL=0"
C="${P}CUT_RHS_NOISE=0"; D="${P}MIP_POLISH_FEAS=0 ${P}DOUBLETON_RESIDUE=0 ${P}MIP_COMPSPLIT_START=0 ENOMOTO_TINYCOEF=0"
q(){ PYTHONPATH=$S/v38e/python timeout 1200 env $2 python3 $S/w38/rseed.py 4 100 9118676 2>/dev/null | grep -a '^RS' | sed "s|^|$1 |"; }
for i in 1 2 3 4; do q none A=1; q A "$A"; q B "$B"; q C "$C"; q AC "$A $C"; q BC "$B $C"; q AB "$A $B"; q ABC "$A $B $C"; q ABCD "$A $B $C $D"; done > $O/multi9118676.txt
python3 - <<P
import re,ast
from collections import Counter,defaultdict
for f in("dev9118676","multi9118676"):
    d=defaultdict(Counter)
    for l in open("$O/"+f+".txt"):
        m=re.match(r"(\S+) RS (\d+) 4T (.*)",l)
        for k,v in ast.literal_eval(m[3]).items(): d[m[1],m[2]][k.split()[0]]+=v
    for k in d: print(*k,dict(d[k]))
P
df -h / | tail -1; echo M_END
