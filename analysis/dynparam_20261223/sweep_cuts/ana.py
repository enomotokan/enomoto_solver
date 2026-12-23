"""カットの値の一括の数えの集計 (../sweep_cuts.md): python3 ana.py 結果.jsonl.gz [--detail 値]
値ごと・根と木ごとに、判定した問題の数・ラウンドの数と、半分・2 倍で「印がついた回」「影で採ったカットが変わった回」の割合・問題の数を出す。
割合は問題ごとの割合の平均 (ラウンドの多い問題に引きずられないように)。"""
import gzip, json, math, re, sys
from collections import defaultdict
F = [json.loads(l) for l in gzip.open(sys.argv[1], "rt")]
DET = sys.argv[sys.argv.index("--detail") + 1] if "--detail" in sys.argv else None
R = defaultdict(dict)      # (値, 根/木) -> 問題 -> dict
def put(k, w, p, n, h, d, sh=None): R[(k, w)][p] = {"n": n, "h": h, "d": d, "s": sh}

def add(k, p, h, d):
    """1 問で何度も判定する値 (再スタート・サブ MIP ごと) を足し上げる"""
    x = R[(k, "root")].setdefault(p, {"n": 0, "h": 0, "d": 0, "s": None}); x["n"] += 1; x["h"] += h; x["d"] += d

def sim(L, frm, w, frac=0.01):
    """打ち切りの模型: 反復 frm から w おきに見て、伸びが出発からの伸びの frac 倍未満なら止まる。止まる反復か None (実際に解いた反復まで止まらない)"""
    pts, w, last, k = L["pts"], max(int(w), 1), None, 0
    while (i := int(frm) + k * w) <= L["it1"]:
        k += 1; b = None
        for j, v in pts:
            if j > i: break
            b = v
        if b is None: continue
        if last is not None and (not (b - last >= frac * max(b - L["start"], 0.0)) or b - last <= 1e-12 * max(abs(b), 1.0)): return i
        last = b
    return None
FAIL = ("IterationLimit", "TimeLimit")
def lp(p, Ls):
    Ls = [L for L in Ls if L["st1"] in FAIL + ("Optimal",)]
    n = len(Ls)
    if not n: return
    c = defaultdict(lambda: [0, 0]); ok = 0
    for L in Ls:
        lim = L["lim"]; stop = L["st1"] in FAIL; W = lambda x, m=0.25: max(int(m * x), 50)
        ok += (sim(L, lim, W(lim)) is not None) == stop
        fl = max(L["bgroot"], 2000) if L["bg"] else max(0.1 * L["root"], 1000)
        cm = max(L["nrows"], L["base"])
        def ch(frm, w, frac=0.01): return (sim(L, frm, w, frac) is not None) != stop
        for s, m in enumerate((0.5, 2.0)):
            for key, l2 in (("CUT_LP_WORK_PREV", max(fl, 5 * m * L["ok"], cm)), ("CUTLPCAP_CMULT", max(fl, 5 * L["ok"], m * cm)), ("BG_CUTS_LP_WORK_MIN", max(L["bgroot"], 2000 * m, 5 * L["ok"], cm))):
                if key.startswith("BG") and not L["bg"]: continue
                c[key][s] += int(l2) != lim and ch(l2, W(l2))
            c["ROBUST_WIN"][s] += ch(lim, W(lim, 0.25 * m)); c["ROBUST_FRAC"][s] += ch(lim, W(lim), 0.01 * m)
    for k, (h, d) in c.items(): put(k, "root", p, sum(L["bg"] for L in Ls) if k.startswith("BG") else n, h, d)
    f = [L for L in Ls if L["st1"] in FAIL]
    if f: put("CUTLPCAP_AMIN", "root", p, len(f), sum(L["st"] in FAIL and L["kept"] // 2 >= 2 for L in f), sum(L["ncut"] >= 10 and L["kept"] < 10 for L in f))
    lp.chk[0] += ok; lp.chk[1] += n
lp.chk = [0, 0]
def probe(p, P):
    D, Q, tol, mg = P["def"], P["pool"], P["tol"], P["mingain"]
    def dec(a, b, r):
        if a[0] <= tol and b[0] <= tol: return True
        x, y = (max(v[0], 0) / max(v[1], 1e-3) for v in (a, b)); return max(x, y) > r * max(min(x, y), 1e-12)
    pick = lambda m: int(m > 0 and Q[m - 1][0] > mg and Q[m - 1][0] > D[m - 1][0] + tol)
    m = min(len(D), len(Q)); e = P["early"]
    if not m: return
    # 結果が分からない (もっと回す必要がある) ものは変わりうるとして数える
    def run(k, r, wb, tb):
        if dec(D[0], Q[0], r): return pick(1)
        w1 = D[0][1] + Q[0][1]
        if w1 >= wb: return pick(1)
        if w1 * k > wb - w1: return pick(1)
        for i in range(k):
            if i >= m: return None if (e in ("after round 1", "unaffordable", "work budget") or i < P["k"] and len(Q) < P["k"]) else pick(m)
            if i and dec(D[i], Q[i], r): return pick(i + 1)
        return pick(k)
    now = P["pick"]; B = P["budget"]
    for key, a in (("PROBE_ROUNDS", lambda s: run([3, 12][s], P["ratio"], B, 1)), ("PROBE_RATIO", lambda s: run(P["k"], P["ratio"] * [.5, 2][s], B, 1)), ("PROBE_WORK", lambda s: run(P["k"], P["ratio"], B * [.5, 2][s], 1))):
        v = [a(0), a(1)]; put(key, "root", p, 1, int(v[0] != now), int(v[1] != now), [None if x is None else x != now for x in v])
    put("PROBE_TIME_FRAC", "root", p, 1, int(P["tk"] > 0.5 * P["tkbudget"]), int(P["tk"] >= P["tkbudget"]))
glob = {"root": [0] * 6, "node": [0] * 6}; nprob = 0
for r in F:
    p = r["problem"]; Ls = []; nprob += 1
    for l in r["lines"]:
        if l.startswith("DYNCUTS "):
            for w, o in json.loads(l[8:]).items():
                glob[w] = [a + b for a, b in zip(glob[w], o["g"])]
                for k, v in o["k"].items():
                    if v["m"][0] or v["h"][0] or v["d"][0]: put(k, w, p, v["m"][0], v["m"][1], v["m"][2], (v["h"], v["d"]))
        elif l.startswith("DYNLP "): Ls.append(json.loads(l[6:].replace("inf", "1e300").replace("NaN", "0")))
        elif l.startswith("DYNPROBE "): probe(p, json.loads(l[9:].replace("inf", "1e300")))
        elif m := re.search(r"fixed-charge check: vb rows (\d+) of (\d+), continuous with vb (\d+) of (\d+)", l):
            a, b, c, d = map(int, m.groups()); fr, fc = a / max(b, 1), c / max(d, 1)
            for k, f in (("FC_ROW_FRAC", lambda t: fr >= .7 * t and fc >= .9), ("FC_COL_FRAC", lambda t: fr >= .7 and fc >= min(.9 * t, 1)), ("FC_NODE_ROW_FRAC", lambda t: fr >= .5 * t and fc >= .9)):
                add(k, p, int(d > 0 and f(.5) != f(1)), int(d > 0 and (f(min(2, 1 / .7)) if "NODE" not in k else f(2)) != f(1)))
        elif m := re.search(r"NODECNT root gate.*root chosen (\d+) \(path (\d+)\)", l):
            v = int(m[2]); put("NODECNT_ROOT_PATH", "root", p, 1, int((v >= 2) != (v >= 5)), int((v >= 10) != (v >= 5)))
    lp(p, Ls)
print(f"問題 {nprob}。影: 根 {glob['root']}、木 {glob['node']} (分離のラウンド, 影のラウンド, 飛ばした影, 値を変えない影が同じ, 違う, 影の ns)。LP の打ち切りの模型と実際の一致 {lp.chk[0]}/{lp.chk[1]}\n")
print("| 値 | 所 | 問題 | 判定 | 半分: 印の問題・割合 | 影で変わった問題・割合・違い | 手間比 | 2 倍: 印の問題・割合 | 影で変わった問題・割合・違い | 手間比 |\n|---|---|---|---|---|---|---|---|---|---|")
def cell(v, i):
    k = "hd"[i]; a = [(x[k] / x["n"] if x["n"] else 0) for x in v]; s = f"{sum(x > 0 for x in a)} ({sum(a) / len(a):.2f})"
    sh = [x["s"][i] for x in v if x["s"] and isinstance(x["s"], tuple)]; sh = [t for t in sh if t[0]]
    if not sh: return s, "-", "-"
    # 影を回さなかった問題 (印がつかない) は変わらないとみて、割合は 印の割合 × 影で変わった割合
    q = [min(1, y) * t[2] / t[0] for y, t in ((x[k] / x["n"] if x["n"] else 1, x["s"][i]) for x in v if x["s"][i][0])]
    return s, f"{sum(t[2] > 0 for t in sh)} ({sum(q) / len(v):.2f}) {sum(t[3] / t[0] for t in sh) / len(sh) / 1e6:.2f}", f"{math.exp(sum(math.log(max(t[4] / t[0] / 1e3, 1e-3)) for t in sh) / len(sh)):.2f}"
for (k, w), o in sorted(R.items(), key=lambda t: t[0]):
    v = list(o.values()); print(f"| {k} | {'根' if w == 'root' else '木'} | {len(v)} | {sum(x['n'] for x in v)} | " + " | ".join(cell(v, 0) + cell(v, 1)) + " |")
if DET:
    for (k, w), o in R.items():
        if k == DET:
            for p, x in o.items(): print(w, p, x)
# --export 出力.jsonl: 領域をまとめて読む台本用に、問題ごとの 1 行 (dyncount の鍵 c_<値>_<root|node>_j/_h/_d = 判定した回・半分で変わる回・2 倍で変わる回)。
# 影のある値の _h/_d は「印の回 × 影で採ったカットが変わった割合」の見積もり (小数)。印だけの回は _mh/_md。影が 1 回も回らなかった側は印の回のまま
if "--export" in sys.argv:
    E = {r["problem"]: {} for r in F}
    for (k, w), o in R.items():
        for p, x in o.items():
            for i, y in enumerate("hd"):
                t = x["s"][i] if isinstance(x["s"], tuple) else None
                E[p][f"c_{k}_{w}_m{y}"] = x[y]; E[p][f"c_{k}_{w}_{y}"] = round(x[y] * t[2] / t[0], 2) if t and t[0] else x[y]
            E[p][f"c_{k}_{w}_j"] = x["n"]
    with open(sys.argv[sys.argv.index("--export") + 1], "w") as f:
        for r in F: f.write(json.dumps({"problem": r["problem"], "threads": r["threads"], "tl": r["tl"], "result": r["result"], "dyncount": E[r["problem"]]}, ensure_ascii=False) + "\n")
