#!/usr/bin/env python3
"""treeinc 手順 5 (印を 1 つずつ変えた腕) の集計。

res_arm_s*_*.jsonl と logs/arm/<p>_s<seed>_<arm>.log.gz を読み、
(問題, 種, 腕) ごとに 最適を見つけた秒・終わった状態と秒・潜りの打ち切り割合・
根のカットの止まり方 (CUTSTOP の reason) と根の下界の閉じ具合 を出す。
最適値と HiGHS の見つけた秒は find.json (66 組の計測) から取る。

  python3 arm_ana.py [結果のあるディレクトリ]   → arm.json と arm.md を書く
"""
import glob, gzip, json, re, statistics, sys
from pathlib import Path

D = Path(__file__).resolve().parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else D
sys.path.insert(0, str(D))
from ana import ours, close, NEW, INC  # noqa: E402

CUTSTOP = re.compile(r"^CUTSTOP (\{.*\})")
FIND = {(x["problem"], x["seed"]): x for x in json.load(open(D / "find.json"))}
ARMS = ["def", "p1k", "p10k", "rens", "cut", "d2", "l", "t"]


def one(r):
    p, s, a = r["problem"], r["seed"], r["arm"]
    f = FIND.get((p, s), {})
    opt = f.get("opt")
    log = SRC / "logs" / "arm" / f"{p}_s{s}_{a}.log.gz"
    o = ours(log, opt)
    res = r["result"]
    cs = []
    try:
        for l in gzip.open(log, "rt"):
            m = CUTSTOP.match(l)
            if m: cs.append(json.loads(m[1]))
    except OSError:
        pass
    # ALNS-CP などのサブ MIP の解は MIP-INC 行が出ないことがある (sct2): new incumbent 行で
    # 最適値と同じ値を持つ最初の行の方が早ければそちらを取る。new incumbent の秒は解き直し
    # (restart) で 0 から数え直すので、直前の MIP-INC と同じ値の組からずれを求めて足す (印 ~)
    try:
        lines = gzip.open(log, "rt").read().splitlines()
    except OSError:
        lines = []
    off, last_inc = 0.0, None
    for l in lines:
        m = INC.match(l)
        if m: last_inc = (float(m[1]), float(m[2])); continue
        m = NEW.match(l)
        if not m: continue
        v, t = float(m[1]), float(m[3])
        if last_inc and (close(v, last_inc[1]) or close(-v, last_inc[1])):
            off = last_inc[0] - t
        if opt is not None and (close(v, opt) or close(-v, opt)):
            if o["find"] is None or t + off < o["find"]["t"] - 1.0:
                o["find"] = {"t": t + off, "node": int(m[2]), "how": m[4] + " ~"}
            break
    d = o.get("dfsbb") or {}
    pl = d.get("plunges") or 0
    rb, rl = res.get("root_bound"), res.get("root_lp_value")
    closed = None
    if opt is not None and rb is not None and rl is not None:
        # 根の LP から最適値までの隔たりのうち、根の下界が閉じた割合 (最適値の向きは下界に近い方を取る)
        o_ = min((opt, -opt), key=lambda v: abs(v - rb))
        den = o_ - rl
        if abs(den) > 1e-9: closed = (rb - rl) / den
    hf = (f.get("highs") or {}).get("find") or {}
    return {
        "problem": p, "seed": s, "arm": a, "host": r["host"], "src": r["src"],
        "status": res.get("status"), "time": res.get("time"),
        "find": (o["find"] or {}).get("t"), "how": (o["find"] or {}).get("how"),
        "cutratio": (d["cut"] / pl) if pl else None, "plunges": pl,
        "cutstop": cs[0]["reason"] if cs else None,
        "rounds": cs[0]["rounds"] if cs else None,
        "closed": closed, "highs_find": hf.get("t"),
        "def_find_66": ((f.get("ours") or {}).get("find") or {}).get("t"),
    }


def fmt(x, n=0):
    return "-" if x is None else (f"{x:.{n}f}" if isinstance(x, float) else str(x))


def main():
    rows = []
    for fn in sorted(glob.glob(str(SRC / "res_arm_s*_*.jsonl"))):
        for l in open(fn):
            if l.strip(): rows.append(one(json.loads(l)))
    json.dump(rows, open(D / "arm.json", "w"), indent=0)
    by = {}
    for x in rows: by.setdefault((x["problem"], x["seed"]), {})[x["arm"]] = x
    arms = [a for a in ARMS if any(a in v for v in by.values())]
    out = ["# 手順 5 の腕: 最適を見つけた秒 (空は 600 秒までに見つけず)", "",
           "括弧は 潜りの打ち切り割合 (work limit で切れた潜り / 潜り)。HiGHS は 66 組の計測の見つけた秒。", "",
           "| 問題 | 種 | HiGHS | " + " | ".join(arms) + " |", "|" + "---|" * (3 + len(arms))]
    for (p, s), v in sorted(by.items()):
        cells = []
        for a in arms:
            x = v.get(a)
            if x is None: cells.append(""); continue
            cells.append(f"{fmt(x['find'])} ({fmt(x['cutratio'], 2)})" if x["find"] is not None else f"— ({fmt(x['cutratio'], 2)})")
        hf = next(iter(v.values()))["highs_find"]
        out.append(f"| {p} | {s} | {fmt(hf)} | " + " | ".join(cells) + " |")
    # d2 は新しい版 (PLUNGEDEEP 入り) の既定。l・t は版を揃えて d2 とも比べる
    for base, cand in (("def", [a for a in arms if a != "def"]), ("d2", [a for a in ("l", "t") if a in arms])):
        if not cand: continue
        out += ["", f"## 腕ごとのまとめ ({base} と同じ組だけで比べる)", "",
                f"| 腕 | 組 | 見つけた組 ({base}) | 両方見つけた組の見つけた秒の比の幾何平均 (腕/{base}) | 速くなった/遅くなった (1.2 倍以上) |",
                "|---|---|---|---|---|"]
        for a in cand:
            pairs = [(v[base], v[a]) for v in by.values() if base in v and a in v]
            both = [(d, x) for d, x in pairs if d["find"] and x["find"]]
            r = [max(x["find"], 0.1) / max(d["find"], 0.1) for d, x in both]
            g = statistics.geometric_mean(r) if r else None
            fast = sum(1 for d, x in pairs if x["find"] and (not d["find"] or x["find"] * 1.2 < d["find"]))
            slow = sum(1 for d, x in pairs if d["find"] and (not x["find"] or x["find"] > d["find"] * 1.2))
            out.append(f"| {a} | {len(pairs)} | {sum(1 for _, x in pairs if x['find'])} ({sum(1 for d, _ in pairs if d['find'])}) | {fmt(g, 2)} | {fast}/{slow} |")
    out += ["", "## 根のカット: def と cut の止まり方と根の下界の閉じた割合", "",
            "| 問題 | 種 | def 止まり方 (回) | def 閉じ | cut 止まり方 (回) | cut 閉じ | def 見つけ | cut 見つけ |",
            "|---|---|---|---|---|---|---|---|"]
    for (p, s), v in sorted(by.items()):
        d, c = v.get("def"), v.get("cut")
        if not d or not c: continue
        out.append(f"| {p} | {s} | {d['cutstop']} ({d['rounds']}) | {fmt(d['closed'], 3)} | {c['cutstop']} ({c['rounds']}) | {fmt(c['closed'], 3)} | {fmt(d['find'])} | {fmt(c['find'])} |")
    (D / "arm.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
