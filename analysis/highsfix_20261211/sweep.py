"""fuzz_smallcoef の BAD の種を仕分ける: python sweep.py ログ
各種について、作った点 x0 の違反、当方の既定・前処理なし・等式と片側の行を相対 1e-9 だけ緩めた問題の結果、
実行不能と判定した場所 (ENOMOTO_DEBUG_PRESOLVE_INFEAS) を出す。子プロセスで当方を解く。"""
import os, re, subprocess, sys
log = sys.argv[1]
seeds = []
for line in open(log):
    m = re.match(r"^(BAD|REFBAD) (\d+) (\S+) (\S+) (\S+) (\S+)", line)
    if m:
        seeds.append((int(m.group(2)), line.strip()))
CODE = r'''
import sys, os; s=int(sys.argv[1]); mode=sys.argv[2]; sys.argv=[sys.argv[0],"0"]
import fuzz_smallcoef as F
lp, x0 = F.gen(s, True)
lo,up,c,it,rows,rlo,rup = lp
if mode == "relax":
    t=1e-9
    rlo=[l - t*(1+abs(l)) if l>-F.inf else l for l in rlo]; rup=[u + t*(1+abs(u)) if u<F.inf else u for u in rup]
    lp=(lo,up,c,it,rows,rlo,rup)
if mode == "x0":
    viol=0.0
    for r,l,u in zip(rows,rlo,rup):
        a=sum(v*x0[j] for j,v in r); sc=1+max(abs(l) if l>-F.inf else 0, abs(u) if u<F.inf else 0)
        viol=max(viol, (l-a)/sc if l>-F.inf else 0, (a-u)/sc if u<F.inf else 0)
    print("X0VIOL %.1e" % viol); sys.exit()
st, ov, x = F.ours(lp)
print("RES", st, ov, F.feasible(lp, x) if x else "")
'''
open("/tmp/claude-0/-home-user-enomoto-solver/aedc10ff-c9bf-587f-8d53-288ffd6680e7/scratchpad/sweep_one.py","w").write(CODE)
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["ENOMOTO_MIP_THREADS"] = "1"; env0["ENOMOTO_MIP_REL_GAP"] = "1e-9"
env0["PYTHONPATH"] = os.getcwd()
def run(s, mode, extra={}):
    e = dict(env0); e.update(extra)
    r = subprocess.run([sys.executable, "/tmp/claude-0/-home-user-enomoto-solver/aedc10ff-c9bf-587f-8d53-288ffd6680e7/scratchpad/sweep_one.py", str(s), mode], capture_output=True, text=True, env=e, timeout=600)
    out = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith(("RES", "X0VIOL", "PRESOLVE_INFEAS", "PROP_INFEAS"))]
    return " ".join(out)
for s, line in seeds:
    print("##", line)
    print("  x0     :", run(s, "x0"))
    print("  def    :", run(s, "def", {"ENOMOTO_DEBUG_PRESOLVE_INFEAS": "1"}))
    print("  nopre  :", run(s, "def", {"ENOMOTO_MIP_NO_PRESOLVE": "1"}))
    print("  relax  :", run(s, "relax"))
    sys.stdout.flush()
