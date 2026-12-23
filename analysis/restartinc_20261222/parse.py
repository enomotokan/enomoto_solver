"""restartinc の結果のまとめ: python3 parse.py → parse.md・parse.json。
- 組 (問題, 種) ごとに def と rinc を並べる: 状態・秒・最後の解・節の数・primal integral (PI)・解探しの手間。
- PI: 時刻 t の暫定解 z(t) について gap(t) = |z(t)-z*| / max(|z(t)|, |z*|) (暫定解なしは 1) を 0〜600 秒で積分した値 (秒)。
  z* は同じ問題の全部の行 (腕・種) の最後の解の最良。z(t) はログの「new incumbent」行 (行頭の始めからの秒) から取る
  (再スタートの後の回の行も同じ目的関数の値で出る)。最小化の問題だけ (この 8 問はどれも最小化)。
- 解探しの手間: 最後の TICKS 行の heur、ALNS-CP の calls の和、sub-MIP の行の数、それに RSTINC の FJ の秒の和。"""
import glob, gzip, json, re, statistics as st
from pathlib import Path
D = Path(__file__).resolve().parent
rows = [json.loads(l) for f in sorted(glob.glob(str(D / "res_*.jsonl"))) for l in open(f)]
rows = [r for r in rows if isinstance(r.get("result"), dict) and "time" in r["result"]]
TL = 600.0
RX_T = re.compile(r"^\[\s*([0-9.]+)\]")


def logstat(r):
    f = D / "logs" / f"{r['problem']}_s{r['seed']}_t{r['threads']}_{r['arm']}.log.gz"
    inc = []; heur = None; alns = 0; subs = 0; fj = 0.0; fjn = 0
    for l in gzip.open(f, "rt", errors="replace"):
        m = RX_T.match(l)
        if not m: continue
        t = float(m.group(1))
        if "MIP: new incumbent" in l:
            z = float(l.split("new incumbent", 1)[1].split()[0]); inc.append((t, z))
        elif "MIP: TICKS cpu" in l and " heur " in l:
            heur = int(l.split(" heur ")[1].split()[0])
        elif "ALNS-CP summary: calls [" in l:
            alns += sum(int(x) for x in l.split("calls [")[1].split("]")[0].split(","))
        elif "sub-MIP:" in l and "free columns" in l:
            subs += 1
        elif "MIP: RSTINC:" in l:
            mm = re.search(r"\(([0-9.]+)s\)", l); fjn += 1
            if mm: fj += float(mm.group(1))
    return inc, heur, alns, subs, fj, fjn


def pint(inc, zs, end):
    gap = lambda z: 0.0 if z == zs else abs(z - zs) / max(abs(z), abs(zs), 1e-9)
    pi = 0.0; tp = 0.0; g = 1.0; best = None
    for t, z in inc:
        t = min(t, end)
        if best is not None and z >= best: continue
        pi += g * (t - tp); tp = t; best = z; g = gap(z)
    return pi + g * (end - tp)


stats = {}
for r in rows:
    stats[(r["problem"], r["seed"], r["arm"])] = logstat(r)
best = {}
for r in rows:
    z = r["result"].get("objective")
    if z is not None: best[r["problem"]] = min(best.get(r["problem"], z), z)
out = []
for r in rows:
    inc, heur, alns, subs, fj, fjn = stats[(r["problem"], r["seed"], r["arm"])]
    R = r["result"]
    out.append(dict(problem=r["problem"], seed=r["seed"], arm=r["arm"], host=r["host"], status=R["status"], time=R["time"],
                    obj=R.get("objective"), nodes=R.get("nodes"), restarts=R.get("restarts", r.get("restarts")),
                    drops=r.get("drops"), rinc_used=r.get("rinc_used"), rinc_dropped=r.get("rinc_dropped"),
                    pi=pint(inc, best[r["problem"]], min(R["time"], TL)), heur=heur, alns=alns, subs=subs, fj_s=fj, fj_n=fjn))
json.dump(out, open(D / "parse.json", "w"), indent=1, ensure_ascii=False)
by = {(o["problem"], o["seed"], o["arm"]): o for o in out}
pairs = sorted({(o["problem"], o["seed"]) for o in out if (o["problem"], o["seed"], "def") in by and (o["problem"], o["seed"], "rinc") in by})
L = ["| 問題 | 種 | 台 | 状態 def / rinc | 秒 def / rinc | 最後の解 def / rinc | PI def / rinc | 節 def / rinc | heur ticks def / rinc | ALNS def / rinc | sub-MIP def / rinc | 捨て def | 直した / 直せず (FJ 秒) |",
     "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
f = lambda x, n=1: "-" if x is None else (f"{x:.{n}f}" if isinstance(x, float) else str(x))
g = lambda x: "-" if x is None else f"{x:.10g}"
for p, s in pairs:
    a, b = by[(p, s, "def")], by[(p, s, "rinc")]
    L.append(f"| {p} | {s} | {a['host']} | {a['status']} / {b['status']} | {f(a['time'])} / {f(b['time'])} | {g(a['obj'])} / {g(b['obj'])} | {f(a['pi'],2)} / {f(b['pi'],2)} | {a['nodes']} / {b['nodes']} | {f(a['heur'])} / {f(b['heur'])} | {a['alns']} / {b['alns']} | {a['subs']} / {b['subs']} | {a['drops']} | {b['rinc_used']} / {b['rinc_dropped']} ({b['fj_s']:.3f}) |")
# まとめ
solved = {arm: sum(by[(p, s, arm)]["status"] == "optimal" for p, s in pairs) for arm in ("def", "rinc")}
both = [(p, s) for p, s in pairs if by[(p, s, "def")]["status"] == by[(p, s, "rinc")]["status"] == "optimal"]
tl = [(p, s) for p, s in pairs if by[(p, s, "def")]["status"] != "optimal" and by[(p, s, "rinc")]["status"] != "optimal"]
gm = lambda xs: st.geometric_mean(xs) if xs else float("nan")
used = [(p, s) for p, s in pairs if (by[(p, s, "rinc")]["rinc_used"] or 0) > 0]
cmp = lambda P: (sum(by[(p, s, "rinc")]["obj"] < by[(p, s, "def")]["obj"] - 1e-6 for p, s in P), sum(by[(p, s, "rinc")]["obj"] > by[(p, s, "def")]["obj"] + 1e-6 for p, s in P))
S = [f"- 組 {len(pairs)}。解けた数 def {solved['def']} / rinc {solved['rinc']}。",
     f"- 両方解けた {len(both)} 組の秒の比 (rinc/def) の幾何平均 {gm([by[(p,s,'rinc')]['time']/by[(p,s,'def')]['time'] for p,s in both]):.3f}"
     f" ({', '.join(f'{p} s{s} {by[(p,s,chr(114)+chr(105)+chr(110)+chr(99))][chr(116)+chr(105)+chr(109)+chr(101)]/by[(p,s,chr(100)+chr(101)+chr(102))][chr(116)+chr(105)+chr(109)+chr(101)]:.3f}' for p,s in both)})。",
     f"- 両方時間切れの {len(tl)} 組: 最後の解が rinc で良い / 悪い = {cmp(tl)[0]} / {cmp(tl)[1]}、PI の和 def {sum(by[(p,s,'def')]['pi'] for p,s in tl):.2f} / rinc {sum(by[(p,s,'rinc')]['pi'] for p,s in tl):.2f} 秒。",
     f"- RSTINC で直して使った回がある組 {len(used)}: 最後の解が rinc で良い / 悪い = {cmp(used)[0]} / {cmp(used)[1]}、PI の和 def {sum(by[(p,s,'def')]['pi'] for p,s in used):.2f} / rinc {sum(by[(p,s,'rinc')]['pi'] for p,s in used):.2f} 秒。",
     f"- 解探しの手間の和 (全組): heur ticks def {sum(by[(p,s,'def')]['heur'] or 0 for p,s in pairs)} / rinc {sum(by[(p,s,'rinc')]['heur'] or 0 for p,s in pairs)}、ALNS-CP の呼び出し def {sum(by[(p,s,'def')]['alns'] for p,s in pairs)} / rinc {sum(by[(p,s,'rinc')]['alns'] for p,s in pairs)}、sub-MIP def {sum(by[(p,s,'def')]['subs'] for p,s in pairs)} / rinc {sum(by[(p,s,'rinc')]['subs'] for p,s in pairs)}、RSTINC の FJ の秒の和 {sum(by[(p,s,'rinc')]['fj_s'] for p,s in pairs):.3f} ({sum(by[(p,s,'rinc')]['fj_n'] for p,s in pairs)} 回)。"]
open(D / "parse.md", "w").write("\n".join(S) + "\n\n" + "\n".join(L) + "\n")
print("\n".join(S)); print("\n".join(L))

# 時間の比 (rinc/def): (時間+1) の幾何平均 (時間切れは 600 秒)。区間は組を引き直すブートストラップの 95% (2 万回、種 0)。
# 問題ごとの表: 種 1〜3 の (def → rinc) の秒・最後の解。
import math, random
lr = [math.log((min(by[(p, s, "rinc")]["time"], TL) + 1) / (min(by[(p, s, "def")]["time"], TL) + 1)) for p, s in pairs]
rng = random.Random(0)
bs = sorted(math.exp(sum(rng.choice(lr) for _ in lr) / len(lr)) for _ in range(20000))
R = [f"- 時間の比 (rinc/def、(時間+1) の幾何平均、時間切れは 600 秒): {len(pairs)} 組で {math.exp(sum(lr)/len(lr)):.3f} [{bs[500]:.3f}, {bs[19499]:.3f}] (組を引き直すブートストラップの 95%)。",
     "", "| 問題 | 種 1 def → rinc | 種 2 def → rinc | 種 3 def → rinc |", "|---|---|---|---|"]
cell = lambda o: f"{'opt' if o['status']=='optimal' else 'TL'} {o['time']:.1f}s {g(o['obj'])}"
for p in sorted({p for p, _ in pairs}):
    R.append(f"| {p} | " + " | ".join(f"{cell(by[(p,s,'def')])} → {cell(by[(p,s,'rinc')])}" if (p, s) in pairs else "-" for s in (1, 2, 3)) + " |")
open(D / "parse.md", "a").write("\n" + "\n".join(R) + "\n")
print("\n".join(R))
