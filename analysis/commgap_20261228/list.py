"""当方が 4T 600 秒で解けず、COPT が Mittelmann の表で 120 秒以内に解いた問題の一覧 (HEAD5 の依頼 1・2、計測なし)。
python analysis/commgap_20261228/list.py > analysis/commgap_20261228/list.txt
- 当方: analysis/rel240f_20261223 の def_t4・def_t1 (版 6e171bfd5、種 1、600 秒)。
- Mittelmann: analysis/bench_pos_20261202/raw/modified.*.res (12 スレッド・7200 秒、Ryzen 9 5900X。秒はそのまま、橋の係数で直さない)。
- 手元の HiGHS・SCIP: analysis/rel240d_20261209 の highs_t4 (HiGHS 1.16.1、4T)・scip_t1 (SCIP 10.0.2、1T)、600 秒。
- 最適値: analysis/rel240c_20261204/solu.json。
- 差の側: 主のずれ = |暫定解 − 最適| / |最適|、双対のずれ = |最適 − 下界| / |最適| (最適が 0 なら差そのもの)。最適が inf (実行不能) の問題は - 。
- 根で閉じた割合 = (根の下界 − 根の LP の値) / (最適 − 根の LP の値)。"""
import glob, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parent
sys.path.insert(0, str(A / "bench_pos_20261202"))
from pos import read_mitt
sys.path.pop(0)

def load(pats):
    R = {}
    for p in pats:
        for f in sorted(glob.glob(str(A / p))):
            for l in open(f):
                if not l.strip(): continue
                r = json.loads(l); k = (r["problem"], r["cfg"])
                if k in R and R[k].get("retake") and not r.get("retake"): continue
                if k not in R or r.get("retake") or str(r["result"].get("status")).lower() != "crash": R[k] = r
    return R
F = load(["rel240f_20261223/res_s*.jsonl"])
R0 = load(["rel240d_20261209/res_s*.jsonl", "rel240d_20261209/res_retake_*.jsonl"])
SOLU = json.loads((A / "rel240c_20261204/solu.json").read_text())
M, _ = read_mitt()
def st(r): s = str(r["result"].get("status") or "").lower(); return "time_limit" if s == "time limit reached" else s
def ok(r): return r is not None and st(r) in ("optimal", "infeasible")
def num(v): return v if isinstance(v, (int, float)) and math.isfinite(v) and abs(v) < 1e19 else None
def mark(r): return "-" if r is None else (f"{r['result']['time']:.0f}" if ok(r) else "×")
def mm(s, p):
    v = M.get(s, {}).get(p); return "-" if v is None else (f"{v[0]:.0f}" if v[1] else "×")

probs = sorted({p for p, c in F})
out = []
for p in probs:
    r4, r1 = F.get((p, "def_t4")), F.get((p, "def_t1"))
    c = M["copt"].get(p)
    if ok(r4) or c is None or not c[1] or c[0] > 120: continue
    out.append(p)
print(f"当方 4T 600 秒で解けず、COPT ≤ 120 秒: {len(out)} 問 (うち Optverse も 600 秒以内: {sum(1 for p in out if M['optverse'].get(p, (0, False))[1] and M['optverse'][p][0] <= 600)})")
print("列: COPT・OPTV・HiGHS・SCIP・SCIPCO は Mittelmann の秒 (× は 7200 秒で解けず)、hl4・sc1 は手元の HiGHS 4T・SCIP 1T の 600 秒 (× は解けず)、")
print("    1T は当方 def_t1、状態は 4T の終わり。主ずれ・双ずれは最適値との相対の差 (主 - は暫定解なし)、根閉 は根で閉じた割合、根LP は根の LP の秒、初解 は最初の暫定解の秒。")
print(f"{'問題':28s} {'COPT':>5s} {'OPTV':>5s} {'HiGHS':>5s} {'SCIP':>5s} {'SCPCO':>5s} {'hl4':>4s} {'sc1':>4s} {'1T':>4s} {'主ずれ':>8s} {'双ずれ':>8s} {'根閉':>5s} {'ノード':>8s} {'根LP':>6s} {'初解':>6s} 型")
rows = []
for p in out:
    r = F[(p, "def_t4")]; r1 = F.get((p, "def_t1")); x = r["result"]; s = SOLU.get(p, {})
    opt = s.get("value") if s.get("kind") == "opt" else None
    obj, bd = num(x.get("objective")), num(x.get("bound"))
    sc = (abs(opt) if abs(opt) > 1e-9 else 1.0) if opt is not None else None
    pg = abs(obj - opt) / sc if (obj is not None and opt is not None) else None
    dg = abs(opt - bd) / sc if (bd is not None and opt is not None) else None
    rb, rl = num(x.get("root_bound")), num(x.get("root_lp_value"))
    rc = (rb - rl) / (opt - rl) if (rb is not None and rl is not None and opt is not None and abs(opt - rl) > 1e-9) else None
    nodes = x.get("nodes") or 0; rlt = x.get("root_lp_time"); fs = x.get("first_solution_time")
    # 型の仮の当て (人が見て直す): c 根や LP が重い、b 解なし・悪い、a 解は良いが下界、d ノードは回る
    if rlt is None or rlt > 60 or nodes <= 1: ty = "c"
    elif obj is None or (pg is not None and pg > 1e-3 and (dg is None or pg >= dg)): ty = "b"
    elif nodes >= 20000: ty = "d"
    else: ty = "a"
    f = lambda v, w, fmt: (fmt % v).rjust(w) if v is not None else "-".rjust(w)
    print(f"{p:28s} {mm('copt',p):>5s} {mm('optverse',p):>5s} {mm('highs',p):>5s} {mm('scip',p):>5s} {mm('scipco',p):>5s} "
          f"{mark(R0.get((p,'highs_t4'))):>4s} {mark(R0.get((p,'scip_t1'))):>4s} {mark(r1):>4s} {f(pg,8,'%.2e')} {f(dg,8,'%.2e')} {f(rc,5,'%.2f')} "
          f"{nodes:8d} {f(rlt,6,'%.1f')} {f(fs,6,'%.1f')} {ty}")
