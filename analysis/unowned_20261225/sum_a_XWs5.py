"""案 A (既定 def_t1 と G5SEQ_CONT=q の q_t1) の表。使い方: python3 sum_a_XWs5.py [結果の jsonl]"""
import gzip, json, math, os, sys
H = os.path.dirname(os.path.abspath(__file__))
fn = sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, "res_a.jsonl")
d = {}
for l in open(fn):
    r = json.loads(l)
    d[r["problem"], r["seed"], r["tag"]] = r


def won(p, s, t):
    """最初の「solving the root LP」の後、次の「root LP 値」の前の G5SEQ q の行 (根の LP で採った側)"""
    f = os.path.join(H, "logs", f"{t}_{p}_s{s}_ours.log.gz")
    on, out = False, "-"
    for l in gzip.open(f, "rt", errors="replace"):
        if "solving the root LP" in l:
            on = True
        elif on and l.startswith("MIP G5SEQ q:"):
            out = l.split("q: ", 1)[1].strip()
        elif on and l.startswith("MIP: root LP ") and "iters" in l:
            break
    return out


def f(v, n=1):
    return "-" if v is None else f"{v:.{n}f}"


print("| 問題 | 種 | 腕 | 状態 | 全体 (秒) | 根の LP (秒) | 根の値 | 根の下界 | 最後の下界 | 解 | ノード | RSS (MB) |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
ps = []
for k in d:
    if k[:2] not in ps:
        ps.append(k[:2])
order = list(dict.fromkeys(q[0] for q in ps))
ps.sort(key=lambda k: (order.index(k[0]), k[1]))
R = {}
for p, s in ps:
    for t in ("def_t1", "q_t1"):
        r = d.get((p, s, t))
        if r is None:
            continue
        x = r["result"]
        g = lambda k: f(x.get(k), 6)
        print(f"| {p} | {s} | {t} | {x['status']} | {f(x['time'])} | {f(x.get('root_lp_time'))} | {g('root_lp_value')} | {g('root_bound')} | {g('bound')} | {g('objective')} | {x.get('nodes')} | {r['max_rss_mb']} |")
    a, b = d.get((p, s, "def_t1")), d.get((p, s, "q_t1"))
    if a and b:
        T = lambda r: r["result"]["time"] if r["result"]["status"] == "optimal" else r["tl"]
        R.setdefault(p, []).append(((T(b) + 10) / (T(a) + 10)))
print("\n全体の比 q ÷ 既定 ((秒 + 10)、時間切れは制限の秒)\n")
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v))
for p, v in R.items():
    print(f"- {p}: {gm(v):.3f} (種ごと {' '.join(f'{x:.3f}' for x in v)})")
print(f"- 全部 (問題ごとの幾何平均の幾何平均): {gm([gm(v) for v in R.values()]):.3f}")
print("\n根の LP で採った側 (q)\n")
for p, s in ps:
    if (p, s, "q_t1") in d:
        print(f"- {p} s{s}: {won(p, s, 'q_t1')}")
