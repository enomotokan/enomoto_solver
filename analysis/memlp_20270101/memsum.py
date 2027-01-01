"""python3 memsum.py <前置き> <.so> [上位 10]: memrun.py の出力 (.ev・.pg・.rss・.json) から、段ごとの頂と、頂のときの大きい配列 (同じ呼び出し元をまとめる) を出す。
段 = 印 (M の行) で区切る。頂 = 1 MB 以上の確保の長さの和 + 小さい合計。「載」は実際に載っているページ (RSS の頂の写しから)。"""
import collections, json, re, shutil, subprocess, sys
P, SO = sys.argv[1:3]; TOP = int(sys.argv[3]) if len(sys.argv) > 3 else 10
ev = []; marks = []; small = 0
for n, l in enumerate(open(P + ".ev", errors="replace"), 1):
    x = l.split()
    try:
        if x[0] == "A": ev.append((n, float(x[1]), "A", x[2], None, x[3], int(x[4]), int(x[5]), x[6:]))
        elif x[0] == "R": ev.append((n, float(x[1]), "R", x[2], x[3], x[4], int(x[5]), int(x[6]), x[7:]))
        elif x[0] == "F": ev.append((n, float(x[1]), "F", x[2], x[3], None, 0, None, None))
        elif x[0] == "M": ev.append((n, float(x[1]), "M", x[2], None, None, 0, None, " ".join(x[3:])))
    except (ValueError, IndexError): pass
adr = sorted({a for e in ev if e[2] in "AR" for a in e[8]}); sym = shutil.which("llvm-symbolizer"); loc = {}
o = subprocess.run([sym, "--obj=" + SO, "--inlines", "--no-demangle", "--relativenames"], input="\n".join(hex(int(a, 16) - 1) if len(a) < 12 else "0x0" for a in adr) + "\n", capture_output=True, text=True).stdout
for a, b in zip(adr, o.split("\n\n")):
    fr = []
    for ln in b.strip().splitlines()[1::2]:
        m = re.search(r"(src/[\w/]+\.rs):(\d+)", ln)
        if m and not re.search(r"/rustc/|registry|library/", ln) and m[1] != "src/lib.rs": fr.append(f"{m[1][4:]}:{m[2]}")
        else:
            m = re.search(r"registry/src/[^/]+/([\w-]+?)-[\d.]+/.*?(\w+\.rs):(\d+)", ln)
            if m and not m[1].startswith("rayon"): fr.append(f"({m[1]} {m[2]}:{m[3]})")
    loc[a] = fr
def where(st):
    f = [y for a in st for y in loc.get(a, [])]; own = [y for y in f if y[0] != "("]; lib = [y for y in f if y[0] == "("]
    return (lib[0] + " < " if lib and f and f[0][0] == "(" else "") + " < ".join(own[:3]) or "?"
t0 = ev[0][1]; live = {}; tot = 0; stage = ("始め", t0); st = []; cur = None
def newst(name, t): return dict(name=name, t0=t, peak=0, tp=t, snap=None)
cur = newst("始め (読み込み)", t0); born = {}; dead = {}
for n, t, k, tid, old, new, sz, sm, x in ev:
    if k == "M":
        cur["t1"] = t; st.append(cur); cur = newst(f"{x} [{tid}]", t)
        cur["peak"] = tot + small; cur["snap"] = dict(live); continue
    if old in live: tot -= live[old][0]; dead[live[old][1]] = t; del live[old]
    if k != "F": live[new] = (sz, n, t, x); tot += sz; small = sm
    if tot + small > cur["peak"]: cur["peak"] = tot + small; cur["tp"] = t; cur["snap"] = dict(live); cur["small"] = small
cur["t1"] = ev[-1][1]; st.append(cur)
print("結果", open(P + ".json").read()); print(f"{'段 (印から次の印まで)':70s} {'始':>7s} {'終':>7s} {'頂 GB':>6s} 時刻")
for s in st:
    if s["t1"] - s["t0"] > 0.3 or s is max(st, key=lambda s: s["peak"]): print(f"{s['name'][:70]:70s} {s['t0']-t0:7.1f} {s['t1']-t0:7.1f} {s['peak']/1e9:6.2f} {s['tp']-t0:.1f}")
try: pg = {i: r for i, _, r in json.loads(open(P + ".pg").read().splitlines()[-1])["live"]}; last = json.loads(open(P + ".pg").read().splitlines()[-1]); print("RSS の最後の写し", last["rss"], "MB", "時刻", round(last["mono"] - t0, 1))
except Exception: pg = {}
def show(s):
    g = collections.defaultdict(list)
    for a, (sz, n, t, x) in s["snap"].items(): g[where(x)].append((sz, t, dead.get(n), pg.get(n)))
    print(f"\n== {s['name']} の頂 {s['peak']/1e9:.2f} GB (1 MB 未満の合計 {s.get('small', 0)/1e9:.2f})")
    for w, v in sorted(g.items(), key=lambda y: -sum(z[0] for z in y[1]))[:TOP]:
        d = [z[2] for z in v]; r = [z[3] for z in v if z[3] is not None]
        print(f"{sum(z[0] for z in v)/1e9:6.2f} GB ×{len(v):<3d} {min(z[1] for z in v)-t0:6.1f}〜{'終わり' if None in d else f'{max(d)-t0:.1f}':>6s} 載 {sum(r)/1e9 if r else float('nan'):5.2f}  {w}")
big = sorted(st, key=lambda s: -s["peak"]); 
for s in sorted({id(s): s for s in [st[0]] + big[:int(sys.argv[4]) if len(sys.argv) > 4 else 2]}.values(), key=lambda s: s["t0"]): show(s)
def who(x):
    f = [y.split(":")[0] for a in x for y in loc.get(a, []) if y[0] != "("]
    for k, v in (("interior_point", "内点法"), ("simplex/dualize", "双対化"), ("simplex/crossover", "クロスオーバー・縮めた問題"), ("simplex/slope", "二段解法"), ("simplex/lu", "LU"), ("presolve", "前処理"), ("model.rs", "モデル"), ("mps.rs", "読み込み")):
        if any(y.startswith(k) for y in f): return v
    return "標準形・その他 (MIP の問題なら MIP の段)"
s = max(st, key=lambda s: s["peak"]); g = collections.Counter(); c = collections.Counter()
for a, (sz, n, t, x) in s["snap"].items(): g[who(x)] += sz; c[who(x)] += 1
print("\n== 一番高い頂の持ち主別:", "、".join(f"{k} {v/1e9:.2f} GB ({c[k]} 本)" for k, v in g.most_common()))
if len(sys.argv) > 5:  # 5 番目に何か渡すと、一番高い頂の全部の配列を持ち主別に
    h = collections.defaultdict(list)
    for a, (sz, n, t, x) in s["snap"].items(): h[who(x), where(x)].append(sz)
    for (o, w), v in sorted(h.items(), key=lambda y: (y[0][0], -sum(y[1]))): print(f"  {o:10s} {sum(v)/1e6:7.0f} MB ×{len(v)} {w[:150]}")
