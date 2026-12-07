"""持ち上げ (LIFTEXPL) の比べの集計。res.jsonl を読み、問題×スレッドごとに印ごとの秒 (種 1・2)、
持ち上げの数、衝突の数、学んだ節の長さと LBD の分布をまとめる。"""
import json, re, sys, math
from collections import defaultdict

TAGS = ["def", "t", "l", "tl", "tlc", "A", "Atl"]
PROBS = ["timtab1", "noswot", "rocI-4-11", "mzzv42z", "bnatt400", "chromaticindex512-7", "bnatt500"]
TL = 300.0
pat = re.compile(r"MIP: LIFTEXPL (tree|lcg): explains (\d+) lifted (\d+) dropped (\d+) weakened (\d+) check (\d+) failed (\d+); "
                 r"analyses (\d+) conflicts (\d+); len hist \[([^\]]*)\] lbd hist \[([^\]]*)\]")

rows = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else "res.jsonl")]
D = {}
for r in rows:
    st = {}
    for k in r.get("keep", []):
        m = pat.search(k)
        if m:
            g = m.groups()
            st[g[0]] = dict(zip(["explains", "lifted", "dropped", "weakened", "check", "failed", "analyses", "conflicts"], map(int, g[1:9])))
            st[g[0]]["len"] = [int(x) for x in g[9].split(",")]
            st[g[0]]["lbd"] = [int(x) for x in g[10].split(",")]
    res = r["result"]
    t = res["time"] if res["status"] in ("optimal", "infeasible") else TL
    D[(r["problem"], r["threads"], r["seed"], r["tag"])] = dict(time=t, status=res["status"], nodes=res.get("nodes"),
                                                                 obj=res.get("objective"), bound=res.get("bound"), st=st)

def gm(xs):
    xs = [max(x, 1.0) for x in xs]
    return math.exp(sum(map(math.log, xs)) / len(xs)) if xs else float("nan")

def mean_bucket(h):
    # 区切り [1,2,3,5,10,20,50,inf) の代表値で平均の目安
    rep = [1, 2, 3, 4.5, 8, 15, 35, 70]
    n = sum(h)
    return sum(a * b for a, b in zip(h, rep)) / n if n else float("nan")

print("## 秒 (最適または解なしの証明まで。時間切れは 300 とする。* は時間切れ)。種 1 / 種 2\n")
print("| 問題 | T | " + " | ".join(TAGS) + " |")
print("|---|---|" + "---|" * len(TAGS))
for p in PROBS:
    for th in (1, 4):
        cells = []
        for tg in TAGS:
            v = []
            for s in (1, 2):
                d = D.get((p, th, s, tg))
                v.append("—" if d is None else ("%.0f%s" % (d["time"], "" if d["status"] in ("optimal", "infeasible") else "*")))
            cells.append(" / ".join(v))
        print(f"| {p} | {th} | " + " | ".join(cells) + " |")

print("\n## 幾何平均 (秒、全部そろった組だけ)\n")
for th in (1, 4, None):
    keys = [(p, t, s) for p in PROBS for t in ((1, 4) if th is None else (th,)) for s in (1, 2)
            if all((p, t, s, tg) in D for tg in TAGS)]
    if not keys: continue
    line = " | ".join("%s %.1f" % (tg, gm([D[(p, t, s, tg)]["time"] for p, t, s in keys])) for tg in TAGS)
    print(f"- {'1T+4T' if th is None else str(th)+'T'} ({len(keys)} 組): {line}")
    # 比 (印 / 対応する基準)
    for tg, base in (("t", "def"), ("l", "def"), ("tl", "def"), ("tlc", "def"), ("tlc", "tl"), ("Atl", "A"), ("A", "def")):
        rs = [D[(p, t, s, tg)]["time"] / max(D[(p, t, s, base)]["time"], 1) for p, t, s in keys]
        w = sum(1 for x in rs if x < 0.9); l = sum(1 for x in rs if x > 1.1)
        print(f"  - {tg}/{base}: 幾何平均比 {gm(rs) if False else math.exp(sum(map(math.log, rs))/len(rs)):.3f}  (1 割以上速い {w}・遅い {l})")

print("\n## 持ち上げの数と衝突の数 (種 1・2 の和)。木 / LCG\n")
print("| 問題 | T | 印 | 木: 説明 | 持ち上げ | 落とし | 弱め | 解析 | 衝突 | LCG: 説明 | 持ち上げ | 落とし | 弱め | 解析 | 衝突 |")
print("|---|---|---|" + "---|" * 12)
for p in PROBS:
    for th in (1, 4):
        for tg in TAGS:
            agg = {src: defaultdict(int) for src in ("tree", "lcg")}
            ok = False
            for s in (1, 2):
                d = D.get((p, th, s, tg))
                if not d: continue
                for src in ("tree", "lcg"):
                    if src in d["st"]:
                        ok = True
                        for k, v in d["st"][src].items():
                            if isinstance(v, int): agg[src][k] += v
            if not ok: continue
            c = []
            for src in ("tree", "lcg"):
                a = agg[src]
                c += [a["explains"], a["lifted"], a["dropped"], a["weakened"], a["analyses"], a["conflicts"]]
            print(f"| {p} | {th} | {tg} | " + " | ".join(str(x) for x in c) + " |")

print("\n## 学んだ節の長さと LBD の分布 (種 1・2 の和、区切り ≤1,≤2,≤3,≤5,≤10,≤20,≤50,>50)。平均の目安つき\n")
for src in ("tree", "lcg"):
    print(f"### {'木' if src == 'tree' else 'LCG'}\n")
    print("| 問題 | T | 印 | 節の数 | 長さの分布 | 長さ平均 | LBD の分布 | LBD 平均 |")
    print("|---|---|---|---|---|---|---|---|")
    for p in PROBS:
        for th in (1, 4):
            for tg in TAGS:
                L = [0] * 8; B = [0] * 8; ok = False
                for s in (1, 2):
                    d = D.get((p, th, s, tg))
                    if d and src in d["st"]:
                        ok = True
                        L = [a + b for a, b in zip(L, d["st"][src]["len"])]
                        B = [a + b for a, b in zip(B, d["st"][src]["lbd"])]
                if not ok or sum(L) == 0: continue
                print(f"| {p} | {th} | {tg} | {sum(L)} | {L} | {mean_bucket(L):.1f} | {B} | {mean_bucket(B):.1f} |")
    print()

# 1 秒あたりの衝突 (衝突の数は解いた時間で変わるので、1 秒あたりも出す)
print("## 確かめ: check failed の合計 =", sum(d["st"][s]["failed"] for d in D.values() for s in d["st"]))
print("## 目的値の食い違い (最適で終わった組):")
for p in PROBS:
    objs = set(round(d["obj"], 3) for (pp, *_), d in D.items() if pp == p and d["status"] == "optimal")
    if len(objs) > 1: print("  ", p, objs)
print("行の数:", len(rows))
