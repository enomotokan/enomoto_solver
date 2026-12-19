"""28 問について、ほかのソルバーが解を出すかを既存の記録だけから並べる: python others.py > others.txt (others.json も書く)。
- Mittelmann (12 スレッド・7200 秒、加工した問題、analysis/bench_pos_20261202/raw/modified.*.res): 解けた秒を F = 0.79 で割って手元の秒に直す。
  解けなくても主の値 (列 3) が 1e20 未満なら 7200 秒のうちに解はある (いつ出たかは分からない)。
- 手元の HiGHS 1.15.1 (vshighs_20261117、4 スレッド・600 秒) と手元の SCIP 10.0.2 (vsscip_20261117、逐次・600 秒): Mittelmann の 186 問だけ。
- CP-SAT 9.15 (cpsat_20261202、60 秒・{1, 4} スレッド・種 1) と cpsatab_20261202 (60 秒、4 ワーカー 種 1〜3 ほか)。
- PyPI 0.2.1 (rel240c の v021_t1・v021_t4、600 秒)。"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parent
sys.path.insert(0, str(D))
from rows import P, R  # noqa: E402
F = 0.79
def mitt():
    out = {}
    for f in glob.glob(str(A / "bench_pos_20261202/raw/modified.*.res")):
        k = Path(f).name.split(".")[1]
        for l in open(f):
            if l.startswith("p_"):
                c = l.split()
                try: pv = float(c[2])
                except ValueError: pv = 1e20
                out.setdefault(k, {})[c[0][2:]] = dict(t=round(float(c[5]) / F, 1), ok=c[6] == "ok", sol=abs(pv) < 1e19, primal=pv if abs(pv) < 1e19 else None)
    return out
def load(pat, key):
    out = {}
    for f in sorted(glob.glob(str(A / pat))):
        for l in open(f):
            if l.strip():
                r = json.loads(l); out.setdefault(r["problem"], []).append(r)
    return out
M = mitt()
HL = load("vshighs_20261117/res_[MA]_s*.jsonl", "cfg"); SL = load("vsscip_20261117/res_M_s*.jsonl", "cfg")
CS = load("cpsat_20261202/res_s*.jsonl", "solver"); CF = load("cpsat_20261202/res_fix.jsonl", "solver"); CA = load("cpsatab_20261202/res*.jsonl", "workers")
rows = {}
for p in P:
    d = {}
    d["mitt"] = {k: M[k][p] for k in M if p in M[k]}
    h = [r for r in HL.get(p, []) if r["cfg"] == "highs" and r.get("seed", 1) == 1]
    if h: x = h[0]["result"]; d["highs_loc"] = dict(status=x["status"], obj=x.get("objective"), t=x.get("time"))
    s = [r for r in SL.get(p, []) if r["cfg"] == "scip" and r.get("seed", 1) == 1]
    if s: x = s[0]["result"]; d["scip_loc"] = dict(status=x["status"], obj=x.get("objective"), t=x.get("time"), first=x.get("first_solution_time"))
    for r in CS.get(p, []) + CF.get(p, []):
        if r["solver"] == "cpsat":
            x = r["result"]; d[f"cpsat_t{r['threads']}"] = dict(status=x["status"], obj=x.get("objective"), first=x.get("first_solution_time"))
    ca = [(r["workers"], r.get("seed"), r.get("tag"), r["result"].get("status"), r["result"].get("objective"), (r.get("inc") or [[None]])[0][0]) for r in CA.get(p, [])]
    if ca: d["cpsatab"] = ca
    for c in ("v021_t1", "v021_t4"):
        x = R[(p, c)]["result"]; d[c] = dict(status=x.get("status"), obj=x.get("objective"), first=x.get("first_solution_time"))
    rows[p] = d
json.dump(rows, open(D / "others.json", "w"), indent=1, ensure_ascii=False)
def fm(m):
    if not m: return "—"
    if m["ok"] and not m["sol"]: return f"不能 {m['t']:.0f}"
    if m["ok"] and m["t"] <= 600: return f"{m['t']:.0f}"
    if m["ok"]: return f"{m['t']:.0f}(>600)"
    return "解あり×" if m["sol"] else "解なし×"
def fc(x):
    if not x: return "—"
    return ("解" + (f" {x['first']:.0f}s" if x.get("first") else "")) if x.get("obj") is not None else "なし"
print("| 問題 | COPT | Optverse | HiGHS(M) | SCIPCO | FiberSCIP | SCIP(M) | HiGHS 手元 4T | SCIP 手元 1T | CP-SAT 1T・4T (60 秒) | v021 1T・4T |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for p, d in rows.items():
    m = d["mitt"]
    hl = d.get("highs_loc"); sl = d.get("scip_loc")
    hs = "—" if not hl else (f"{'解' if hl['obj'] is not None and abs(hl['obj']) < 1e30 else 'なし'} ({hl['status'][:12]} {(hl['t'] or 0):.0f}s)")
    ss = "—" if not sl else (f"{'解' if sl['obj'] is not None and abs(sl['obj']) < 1e30 else 'なし'} ({str(sl['status'])[:12]} {(sl['t'] or 0):.0f}s)")
    print(f"| {p} | {fm(m.get('copt'))} | {fm(m.get('optverse'))} | {fm(m.get('highs'))} | {fm(m.get('scipco'))} | {fm(m.get('fscip'))} | {fm(m.get('scip'))} | {hs} | {ss} | "
          f"{fc(d.get('cpsat_t1'))}・{fc(d.get('cpsat_t4'))} | {fc(d['v021_t1'])}・{fc(d['v021_t4'])} |")
print("\nMittelmann の欄: 数字は解けた秒を 0.79 で割った手元相当 (600 秒相当を越えれば (>600))。解あり× = 7200 秒で解けないが解はある、解なし× = 7200 秒で解なし、不能 N = 実行不能を N 秒相当で証明。")
