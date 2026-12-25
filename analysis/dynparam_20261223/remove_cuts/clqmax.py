"""11 個のうち CLIQUE_MAX だけを 100 に戻した形 (rmz_clq100) を、上限なしの既定 (rmz_new) と P58・1T で比べる: python3 clqmax.py 作業木 分
(1) 種 3・100 秒を 4 本並列で走らせ、道筋 (状態・ノード数・根の下界) の違う問題を探す (res_clqmax_path.jsonl)。
(2) 違った問題 (mzzv11 は res_mzzv11.jsonl で済み) を種 1〜4・300 秒・直列で続けて走らせる (res_clqmax.jsonl)。分を過ぎたら組の切れ目で止まる。"""
import json, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = sys.argv[1]; T1 = time.time() + 60 * float(sys.argv[2])
P = list(dict.fromkeys(j[0] for j in json.load(open(D.parent / "jobs_dc2.json")))); A = [("new", {}), ("clq100", {"ENOMOTO_T_MIP_CLIQUE_MAX": "100"})]
S = Path("/tmp/claude-0/s/311986167939/scratchpad"); run = lambda j, o: [sys.executable, str(D.parent / "run_dc.py"), str(j), str(o), WT]
out = D / "res_clqmax_path.jsonl"
if not out.exists():
    ps = []
    for k in range(4):
        J = S / f"cm{k}.json"; J.write_text(json.dumps([[p, "ours", 3, 100, "rmzp_" + a, e] for p in P[k::4] for a, e in A])); (S / f"cm{k}.jsonl").unlink(missing_ok=True)
        ps.append(subprocess.Popen(run(J, S / f"cm{k}.jsonl"), stdout=subprocess.DEVNULL))
    assert all(p.wait() == 0 for p in ps)
    out.write_text("".join((S / f"cm{k}.jsonl").read_text() for k in range(4)))
R = {}
for r in map(json.loads, open(out)): R.setdefault(r["problem"], {})[r["tag"][5:]] = r["result"]
def key(x, both): return (x["status"], x["nodes"], x["root_bound"]) if both else (round(x.get("root_bound") or 0, 6),)
diff = [p for p, d in R.items() if key(d["new"], b := all(x["status"] == "optimal" for x in d.values())) != key(d["clq100"], b)]
print("道筋の違う問題", len(diff), diff, flush=True)
O = D / "res_clqmax.jsonl"; done = {(r["problem"], r["seed"], r["tag"]) for r in map(json.loads, open(O))} if O.exists() else set(); left = 0
for s in (1, 2, 3, 4):
    for p in [p for p in diff if p != "mzzv11"]:
        g = [[p, "ours", s, 300, "rmz_" + a, e] for a, e in (A if s % 2 else A[::-1]) if (p, s, "rmz_" + a) not in done]
        if not g: continue
        if time.time() > T1: left += len(g); continue
        J = D / "jobs_mz_now.json"; J.write_text(json.dumps(g)); subprocess.run(run(J, O), check=True); J.unlink()
print("残り", left, flush=True)
