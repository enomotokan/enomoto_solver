"""手間 (ticks) の数え不足を関数ごとに並べる (診断ビルド /home/user/es_lc。本体の src は変えない)。
python3 gap.py run <秒> <並列> <問題,...>   perf (cpu-clock 499 Hz、フレームポインタの鎖) で 1T・種 1 を解き、標準エラーの TICKSITE の行も残して out/<問題>.json に集計
python3 gap.py table [上位の数]             out/*.json をまとめて表 (markdown) にする
突き合わせ方: 標本ごとに鎖を内側から外へたどり、「手間を足す行 (TICKSITE の場所) を持つ関数」に初めて当たったら、その標本の CPU 秒をその関数につける。
手間の側は、足した行を含む関数ごとに重み付きの秒を和にする。関数の範囲は src の `fn` の字下げで決める (閉包はそれを囲む関数に入る)。
「外:」は、鎖のどこにも手間を足す関数がない標本。一番内側の src/mip・src/presolve の関数ごとに分ける。
子 = その関数のすぐ内側の src の関数 (手間を足さない)。「自分」はその関数そのもの。数えの道具 (src/ticks.rs) の中の標本は除く。"""
import bisect, collections, glob, gzip, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = Path(os.environ.get("WT", "/home/user/es_lc")); PD = os.environ.get("PERFDIR", "/home/user/perf_tg")
PERF = sorted(glob.glob("/usr/lib/linux-tools*/perf") + glob.glob("/usr/lib/linux-tools/*/perf"))[-1]; HZ = 499
FN = {}
def fns(f):
    if f not in FN:
        L = (WT / f).read_text().split("\n"); out = []
        for i, l in enumerate(L):
            m = re.match(r"(\s*)(?:pub(?:\([^)]*\))?\s+)?(?:const\s+|unsafe\s+|extern\s+\"C\"\s+)*fn\s+(\w+)", l)
            if not m: continue
            if l.rstrip().endswith("}") and "{" in l: e = i
            else: e = next((k for k in range(i + 1, len(L)) if L[k].rstrip() == m[1] + "}"), i)
            out.append((i + 1, e + 1, m[2]))
        FN[f] = out
    return FN[f]
MEMO = {}
def enc(f, n):
    k = (f, n)
    if k not in MEMO:
        c = [x for x in fns(f) if x[0] <= n <= x[1]]
        MEMO[k] = f"{f}:{max(c)[0]} {max(c)[2]}" if c else f"{f} ?"
    return MEMO[k]
def one(p, tl):
    data = f"{PD}/{p}.data"
    so = next((WT / "python/enomoto_solver").glob("_core*.so")).resolve()
    if not os.path.exists(data + ".log.gz"):
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1")
        mps = next(q for q in (Path("/home/user/enomoto_solver/.miplib_cache") / f"{p}.mps", Path("/home/user/mps_bench") / f"{p}.mps") if q.exists())
        r = subprocess.run([PERF, "record", "-F", str(HZ), "-g", "--call-graph", "fp", "-o", data, "--", sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps),
                            "--time-limit", str(tl), "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
        gzip.open(data + ".log.gz", "wt").write(r.stderr + "\n" + r.stdout)
    log = gzip.open(data + ".log.gz", "rt").read()
    # スレッドごとに最後の組だけを使う
    last, cur = {}, {}
    for l in log.splitlines():
        if l.startswith("TICKSITE_END"):
            last.update(cur); cur = {}
        elif l.startswith("TICKSITE "):
            _, th, kd, nm, loc, c, n, w = l.rsplit(" ", 7)[0:8] if l.count(" ") == 7 else re.match(r"(\S+) (\S+) (\S+) (.+) (\S+) (\S+) (\S+) (\S+)$", l).groups()
            cur.setdefault(th, []).append((nm, loc, int(c), int(n), float(w)))
    tick = collections.Counter(); names = collections.defaultdict(collections.Counter)
    for v in last.values():
        for nm, loc, c, n, w in v:
            f, ln = loc.rsplit(":", 1); k = enc(f[f.index("src/"):], int(ln)); tick[k] += w; names[k][nm] += w
    delta = next(int(m[2], 16) - int(m[1], 16) for l in subprocess.run(["readelf", "-lW", str(so)], capture_output=True, text=True).stdout.splitlines() if (m := re.match(r"\s+LOAD\s+(0x\w+)\s+(0x\w+).* R E ", l)))
    out = subprocess.run([PERF, "script", "--no-demangle", "-i", data, "-F", "ip,sym,symoff,dso,dsoff"], capture_output=True, text=True).stdout
    chains = collections.Counter()
    for blk in out.split("\n\n"):
        c = []
        for l in blk.splitlines():
            m = re.match(r"\s*[0-9a-f]+\s+(.+?)(?:\+0x[0-9a-f]+)?\s+\(([^()]*?)(?:\+0x([0-9a-f]+))?\)$", l)
            if m and "_core" in m[2] and m[3]: c.append(int(m[3], 16) + delta - (1 if c else 0))
            elif m and not c: c.append(-1)
        chains[tuple(a for a in c if a >= 0)] += 1
    ads = sorted({a for c in chains for a in c})
    r = subprocess.run(["llvm-symbolizer", "--obj=" + str(so), "--inlines", "--demangle"], input="\n".join(map(hex, ads)) + "\n", capture_output=True, text=True).stdout
    fr = {}
    for a, g in zip(ads, r.split("\n\n")):
        o = []
        for loc in g.strip().splitlines()[1::2]:
            m = re.search("/" + re.escape(WT.name) + r"/(src/[^:]*):(\d+)", loc)
            if m: o.append("T" if m[1] == "src/ticks.rs" else enc(m[1], int(m[2])))
        fr[a] = o
    cpu = collections.Counter(); child = collections.defaultdict(collections.Counter); inner = collections.defaultdict(collections.Counter); tool = none = tot = 0
    for c, n in chains.items():
        fs = [f for a in c for f in fr.get(a, []) if not f.startswith("src/lib.rs")]; tot += n
        if fs and fs[0] == "T": tool += n; continue
        fs = [f for f in fs if f != "T"]
        i = next((i for i, f in enumerate(fs) if f in tick), None)
        if i is None:
            none += n; i = next((i for i, f in enumerate(fs) if f.startswith(("src/mip/", "src/presolve"))), len(fs) - 1)
            k = "外: " + fs[i] if fs else "(Rust の外: 読み込みなど)"; i = max(i, 0)
        else: k = fs[i]
        cpu[k] += n; child[k][fs[i - 1] if i else "自分"] += n; inner[k][fs[0] if i else "自分"] += n
    s = lambda c: {k: round(v / HZ, 2) for k, v in c.most_common()}
    res = next((json.loads(l) for l in reversed(log.splitlines()) if l.startswith("{")), None)
    js = {"problem": p, "result": {k: res.get(k) for k in ("status", "nodes", "time")} if res else None, "cpu": tot / HZ, "tool": tool / HZ, "outside": none / HZ, "ticks": sum(tick.values()),
          "rows": [[k, round(cpu[k] / HZ, 2), round(tick[k], 2), s(child[k]), s(inner[k]), dict(names[k])] for k in sorted(set(cpu) | set(tick), key=lambda k: tick[k] - cpu[k] / HZ)]}
    json.dump(js, open(D / "out" / f"{p}.json", "w"), ensure_ascii=False, indent=0)
    if os.path.exists(data): os.remove(data)  # 大きいので集計したら消す
    print(p, js["result"], {k: round(js[k], 1) for k in ("cpu", "tool", "outside", "ticks")}, flush=True)
    for k, c, t, ch, inn, _ in js["rows"][:8]: print(f"   {c:7.1f} / {t:7.1f}  {k}  | " + ", ".join(f"{a.split(' ')[-1]} {b}" for a, b in list(inn.items())[:4]), flush=True)
def table(top):
    agg = {}; tot = collections.Counter()
    for f in sorted(glob.glob(str(D / "out/*.json"))):
        j = json.load(open(f))
        for k in ("cpu", "tool", "outside", "ticks"): tot[k] += j[k]
        for k, c, t, ch, inn, _ in j["rows"]:
            a = agg.setdefault(k, {"c": 0, "t": 0, "in": collections.Counter(), "ch": collections.Counter(), "p": []})
            a["c"] += c; a["t"] += t; a["in"].update(inn); a["ch"].update(ch); a["p"].append((c - t, j["problem"], c, t))
    print("合計", {k: round(v) for k, v in tot.items()})
    print("| 順 | 手間を足す関数 | CPU 秒 | 手間の秒 | 比 | 差 | 差の大きい問題 (CPU / 手間) | 中で秒の多い関数 |\n|---|---|---|---|---|---|---|---|")
    for i, (k, a) in enumerate(sorted(agg.items(), key=lambda x: x[1]["t"] - x[1]["c"])[:top], 1):
        ps = ", ".join(f"{p} {c:.0f}/{t:.0f}" for _, p, c, t in sorted(a["p"], reverse=True)[:3])
        inn = ", ".join(f"`{x.split(' ')[-1]}` {v:.0f}" for x, v in a["in"].most_common(4))
        print(f"| {i} | `{k}` | {a['c']:.0f} | {a['t']:.0f} | {a['c'] / a['t']:.1f} | {a['c'] - a['t']:.0f} | {ps} | {inn} |" if a["t"] > 0.05 else f"| {i} | `{k}` | {a['c']:.0f} | {a['t']:.1f} | — | {a['c'] - a['t']:.0f} | {ps} | {inn} |")
def spots(top):
    """手間を足す関数 E と、その中で CPU を使った関数 f の組ごと。不足 = その組の CPU 秒 × (1 − E の手間 ÷ E の CPU) (E の中では手間が CPU に比例して付くとみなす粗い割り振り)。
    問題ごとに計算して足す。手間の方が多い関数の分は引かない"""
    A = {}
    for f in sorted(glob.glob(str(D / "out/*.json"))):
        j = json.load(open(f))
        for k, c, t, ch, inn, _ in j["rows"]:
            if c <= max(t, 0) or k.startswith("(Rust") or "src/model.rs" in k: continue
            for x, v in inn.items():
                a = A.setdefault((k, x), [0, 0, collections.Counter()]); g = v * (1 - max(t, 0) / c)
                a[0] += v; a[1] += g; a[2][j["problem"]] += g
    print("| 順 | 場所 (秒を使った関数) | 手間を足す関数 | CPU 秒 | 不足の秒 (見積もり) | 多い問題 (不足の秒) |\n|---|---|---|---|---|---|")
    for i, ((k, x), a) in enumerate(sorted(A.items(), key=lambda t: -t[1][1])[:top], 1):
        e = k[3:] if k.startswith("外: ") else k; w = e if x == "自分" else x
        print(f"| {i} | `{w}` | {'なし' if k.startswith('外: ') else '同じ' if x == '自分' else '`' + e.split(' ')[-1] + '`'} | {a[0]:.0f} | {a[1]:.0f} | {', '.join(f'{p} {v:.0f}' for p, v in a[2].most_common(3))} |")
GN = {"fact": "LU の分解", "solve": "LU の求解 (FTRAN・BTRAN)", "simplex": "単体法の本体 (LU の外)", "fj": "FJ・Local-MIP", "prop": "伝播・LCG", "sep": "分離・カット", "rest": "前処理・木の世話・その他"}
def gcpu(w):
    """秒を使った関数の、仕事のまとまり"""
    m = re.match(r"(src/\S+?)(?::(\d+))? (\S+)$", w); f, ln, nm = m[1], int(m[2] or 0), m[3]
    if f == "src/simplex/lu.rs": return "fact" if nm == "new" or (0 < ln < 3300 and nm not in ("seg", "row", "is_marked", "mark")) else "solve"
    if f.startswith("src/simplex/") and "lp_fold" not in f and nm != "surplus": return "simplex"
    b = f.split("/")[-1]
    if b in ("fj.rs", "contlp.rs") or "localmip" in f or nm.startswith("fj_"): return "fj"
    if b in ("domain.rs", "lcg.rs", "linlearn.rs", "conflict_pool.rs", "clause_simp.rs", "eqlit.rs"): return "prop"
    if b in ("separation.rs", "cuts.rs", "mcf.rs", "zerohalf.rs", "cutclq.rs", "cutpool.rs", "impcut.rs"): return "sep"
    return "rest"
def gtick(k, nm):
    """手間の種類と足した所の、仕事のまとまり"""
    if "lu.rs" in k: return "fact" if k.endswith(" new") else "solve"
    if any(x in k for x in ("lcg.rs", "linlearn.rs", "conflict_pool.rs", "clause_simp.rs", "hybrid_lcg")): return "prop"
    return {"lp": "simplex", "lpit": "simplex", "prop": "prop", "sep": "sep", "heur": "fj", "lu": "solve", "lum": "solve"}.get(nm, "rest")
def groups(top):
    """仕事のまとまりごと・問題ごとに CPU 秒と手間を突き合わせ、(1) まとまりの表、(2) 不足のあるまとまりの中の場所の表を出す。
    場所の不足 = その場所の CPU 秒 × (1 − まとまりの手間 ÷ まとまりの CPU 秒)。まとまりの中では手間が CPU に比例するとみなす"""
    G = collections.defaultdict(lambda: [0, 0, []]); A = {}
    for f in sorted(glob.glob(str(D / "out/*.json"))):
        j = json.load(open(f)); C = collections.Counter(); T = collections.Counter(); W = collections.Counter()
        for k, c, t, ch, inn, nms in j["rows"]:
            e = k[3:] if k.startswith("外: ") else k
            for nm, v in nms.items(): T[gtick(e, nm)] += v
            if k.startswith("(Rust") or "src/model.rs" in k: continue
            left = c - sum(inn.values())  # 表に残していない細かい関数の分は、手間を足す関数のまとまりへ
            for x, v in [*inn.items(), ("自分", left)]: W[e if x == "自分" else x] += v
        for w, v in W.items(): C[gcpu(w)] += v
        for g in GN: G[g][0] += C[g]; G[g][1] += T[g]; G[g][2].append((C[g] - T[g], j["problem"], C[g], T[g]))
        for w, v in W.items():
            g = gcpu(w)
            if C[g] > T[g]:
                a = A.setdefault(w, [g, 0, 0, collections.Counter()]); d = v * (1 - max(T[g], 0) / C[g]); a[2] += d; a[3][j["problem"]] += d
            A.setdefault(w, [g, 0, 0, collections.Counter()])[1] += v
    print("| まとまり | CPU 秒 | 手間の秒 | 比 | 不足の大きい問題 (CPU/手間) | 数え過ぎの大きい問題 |\n|---|---|---|---|---|---|")
    for g, (c, t, l) in sorted(G.items(), key=lambda x: x[1][1] - x[1][0]):
        l.sort(); fmt = lambda z: ", ".join(f"{p} {a:.0f}/{b:.0f}" for _, p, a, b in z)
        print(f"| {GN[g]} | {c:.0f} | {t:.0f} | {c / t:.2f} | {fmt([x for x in l[::-1][:3] if x[0] > 1])} | {fmt([x for x in l[:2] if x[0] < -1])} |")
    print("\n| 順 | 場所 | まとまり | CPU 秒 | 不足の秒 (見積もり) | 多い問題 (不足の秒) |\n|---|---|---|---|---|---|")
    for i, (w, a) in enumerate(sorted(A.items(), key=lambda t: -t[1][2])[:top], 1):
        print(f"| {i} | `{w}` | {GN[a[0]]} | {a[1]:.0f} | {a[2]:.0f} | {', '.join(f'{p} {v:.0f}' for p, v in a[3].most_common(3))} |")
def over(top):
    A = collections.defaultdict(lambda: [0, 0])
    for f in glob.glob(str(D / "out/*.json")):
        for k, c, t, *_ in json.load(open(f))["rows"]: A[k][0] += c; A[k][1] += t
    print("| 手間を足す関数 | CPU 秒 | 手間の秒 |\n|---|---|---|")
    for k, (c, t) in sorted(A.items(), key=lambda x: x[1][0] - x[1][1])[:top]: print(f"| `{k}` | {c:.0f} | {t:.0f} |")
if sys.argv[1] == "spots": spots(int(sys.argv[2])); sys.exit()
if sys.argv[1] == "groups": groups(int(sys.argv[2])); sys.exit()
if sys.argv[1] == "over": over(int(sys.argv[2])); sys.exit()
if sys.argv[1] == "run":
    with ThreadPoolExecutor(int(sys.argv[3])) as ex: list(ex.map(lambda p: one(p, float(sys.argv[2])), sys.argv[4].split(",")))
else: table(int(sys.argv[2]) if len(sys.argv) > 2 else 20)
