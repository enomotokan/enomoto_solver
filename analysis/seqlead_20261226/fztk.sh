# fuzz: 写しの手間を数える札 (TICKS=1) の上で、上限 1 反復で番の受け渡しを通す (LEAD=f) 形と LEAD=1・0
cd "$(dirname "$0")/../.."; T=$(mktemp -d)
cat > $T/w.py <<'P'
import runpy, sys, inspect
import enomoto_solver
from enomoto_solver import Model
o = Model.solve; sg = inspect.signature(o)
def s(self, *a, **k):
    b = sg.bind(self, *a, **k); n = [x for x in sg.parameters if "thread" in x][0]; b.arguments[n] = 1
    return o(*b.args, **b.kwargs)
Model.solve = s; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name="__main__")
P
for v in f 1 0; do for c in "benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0" "benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000" "scripts/mip_fuzz_vs_highs.py 1000" "scripts/mip_fuzz_fixed_charge.py 200" "scripts/mip_fuzz_mcf.py 100"; do
PYTHONPATH=python:scripts ENOMOTO_MIP_G5SEQ_TICKS=1 ENOMOTO_MIP_G5SEQ_LEAD=$v ENOMOTO_T_MIP_G5SEQ_SIZE=0 ENOMOTO_DEBUG_RACE=1 ENOMOTO_MIP_REL_GAP=1e-9 timeout 1500 python3 $T/w.py $c > $T/o 2> $T/e; echo "TICKS=1 LEAD=$v $c: rc $? $(tail -1 $T/o | cut -c1-160) | 比べ $(grep -c 'G5SEQ scale: unscaled' $T/e) 写し勝ち $(grep -c 'scaled copy won' $T/e)"; done; done
rm -r $T
