"""ROOTPAR2 の段 0 の集計: python analysis/rootpar2_20261211/summ0.py [結果...] → Markdown を標準出力へ
診断 ENOMOTO_MIP_ROOTCPU_DIAG の ROOTCPU 行 (時点: pre = 求解を始めたとき、cuts = 根のカットのループの終わり、heur = 根の解探しの終わり、
tree = 木に入るとき。再スタートがあれば restarts の番号ごとに繰り返す) から、根の段の区間ごとに次を出す。
- 実時間 (外側の入口からの秒の差)、プロセス全体の CPU 秒の差、芯の使い方 = CPU / (4 × 実時間)、空いた芯の秒 = 4 × 実時間 − CPU
- 主 (名前が enomoto-<数> のスレッドで、その区間に一番 CPU を使ったもの)・LCG (`lcg`)・FJ/LocalMIP (`t1primal`)・
  そのほか生きているスレッド・終わったスレッド (全体 − 生きているスレッドの和の差) の CPU 秒
区間: 前処理 (入口 → 最初の pre)、根 LP + カット (pre → cuts)、根の解探し (cuts → heur)、木の前の後処理 (heur → tree)。
再スタートがあれば、最初の pre から最後の tree までを「根の段」として、再スタートの後の分は「再スタート」の区間にまとめる。"""
import glob, json, math, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
files = sys.argv[1:] or sorted(glob.glob(str(D / "res0_*.jsonl")))
R = [json.loads(l) for f in files for l in open(f, encoding="utf-8") if l.strip()]
K = 4


def marks(r):
    out = []
    for l in r["result"].get("lcg", {}).get("lines", []):
        m = re.match(r"ROOTCPU: (\w+) restarts (\d+) wall ([-0-9.eNa]+) cpu ([-0-9.eNa]+) threads (\{.*\})", l)
        if m:
            try:
                th = json.loads(m[5])
            except Exception:  # noqa: BLE001
                continue
            out.append((m[1], int(m[2]), float(m[3]), float(m[4]), {k: v[0] for k, v in th.items()}))
    return out


def seg(a, b):
    """区間 a → b の数え"""
    w = b[2] - a[2]
    c = b[3] - a[3]
    dl = {n: b[4].get(n, 0.0) - a[4].get(n, 0.0) for n in set(a[4]) | set(b[4])}
    enos = {n: v for n, v in dl.items() if re.fullmatch(r"enomoto-\d+", n)}
    main = max(enos.values()) if enos else 0.0
    live = sum(max(0.0, v) for v in dl.values())
    return {"wall": w, "cpu": c, "main": main, "lcg": max(0.0, dl.get("lcg", 0.0)), "fj": max(0.0, dl.get("t1primal", 0.0)),
            "other_live": live - main - max(0.0, dl.get("lcg", 0.0)) - max(0.0, dl.get("t1primal", 0.0)), "dead": c - live}


rows = []
for r in R:
    ms = marks(r)
    tr = [i for i, m in enumerate(ms) if m[0] == "tree"]
    if not tr:
        continue
    t_last = tr[-1]
    # 外側の主の根の段: 木に入る前の最後の restarts 0 の pre (サブ求解の pre を除くため、最初の cuts の直前の pre)
    c0 = [i for i, m in enumerate(ms) if m[0] == "cuts"]
    if not c0:
        continue
    p0 = max([i for i, m in enumerate(ms[:c0[0]]) if m[0] == "pre"], default=None)
    if p0 is None:
        continue
    first = ms[p0]
    T = r["result"].get("time") or 0.0
    segs = {}
    segs["presolve"] = {"wall": first[2], "cpu": first[3]}
    # 最初の根 (restarts 0) の区間
    h0 = next((i for i in range(c0[0], len(ms)) if ms[i][0] == "heur" and ms[i][1] == first[1]), None)
    t0 = next((i for i in range(c0[0], len(ms)) if ms[i][0] == "tree"), None)
    segs["lp_cuts"] = seg(first, ms[c0[0]])
    if h0 is not None and (t0 is None or h0 < t0):
        segs["heur"] = seg(ms[c0[0]], ms[h0])
        segs["post"] = seg(ms[h0], ms[t0]) if t0 is not None else None
    else:
        segs["heur"] = None
        segs["post"] = seg(ms[c0[0]], ms[t0]) if t0 is not None else None
    segs["restart"] = seg(ms[t0], ms[t_last]) if t0 is not None and t_last > t0 else None
    segs["root_all"] = seg(first, ms[t_last])
    rows.append({"p": r["problem"], "set": r["set"], "seed": r["seed"], "T": T, "status": r["result"]["status"], "tree_at": ms[t_last][2], "segs": segs,
                 "restarts": ms[t_last][1]})

print("# ROOTPAR2 段 0: 4T の根の段の CPU の内訳\n")
print(f"- 結果: {', '.join(Path(f).name for f in files)}。回 {len(R)}、ROOTCPU の行がそろった回 {len(rows)}")
print(f"- 版: {sorted({r.get('commit') for r in R})}、台: {sorted({r.get('cpu') for r in R})}\n")


def tot(key, rs, f):
    return sum(f(x["segs"][key]) for x in rs if x["segs"].get(key))


for lab, rs in [("全部", rows), ("P58", [x for x in rows if x["set"] == "p58"]), ("lcgproof", [x for x in rows if x["set"] == "lcgproof"]),
                ("根の段が 5 秒以上", [x for x in rows if x["segs"]["root_all"]["wall"] >= 5])]:
    if not rs:
        continue
    T = sum(x["T"] for x in rs)
    print(f"## {lab} ({len(rs)} 回、全体の実時間の和 {T:.0f} 秒)\n")
    print("| 区間 | 実時間の和 (全体の割合) | CPU の和 | 芯の使い方 | 空いた芯の秒 | 主 | LCG | FJ/LocalMIP | ほか (生) | 終わったスレッド |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    pw = sum(x["segs"]["presolve"]["wall"] for x in rs); pc = sum(x["segs"]["presolve"]["cpu"] for x in rs)
    print(f"| 前処理 (入口 → 求解) | {pw:.0f} ({100 * pw / T:.0f}%) | {pc:.0f} | {pc / (K * pw) if pw else float('nan'):.2f} | {K * pw - pc:.0f} | - | - | - | - | - |")
    for key, name in [("lp_cuts", "根 LP + カットのループ"), ("heur", "根の解探し"), ("post", "後処理 (裏のカットの待ちなど)"), ("restart", "再スタートの後の根"), ("root_all", "根の段の全部 (求解 → 木)")]:
        w = tot(key, rs, lambda s: s["wall"]); c = tot(key, rs, lambda s: s["cpu"])
        if w <= 0:
            continue
        f = lambda k: tot(key, rs, lambda s: s[k])
        print(f"| {name} | {w:.0f} ({100 * w / T:.0f}%) | {c:.0f} | {c / (K * w):.2f} | {K * w - c:.0f} | {f('main'):.0f} | {f('lcg'):.0f} | {f('fj'):.0f} | {f('other_live'):.0f} | {f('dead'):.0f} |")
    print()

print("## 回ごと (根の段の全部が長い順、上位 25)\n")
print("| 問題 | 組 | 状態 | 全体 | 木の始まり | 前処理 | 根 LP + カット (芯) | 解探し (芯) | 後処理 (芯) | 再スタート | 主 / LCG / FJ / ほか / 終わった |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for x in sorted(rows, key=lambda x: -x["segs"]["root_all"]["wall"])[:25]:
    s = x["segs"]
    g = lambda k: (f"{s[k]['wall']:.1f} ({s[k]['cpu'] / (K * s[k]['wall']):.2f})" if s.get(k) and s[k]["wall"] > 0.01 else "-")
    a = s["root_all"]
    print(f"| {x['p']} | {x['set']} | {x['status']} | {x['T']:.1f} | {x['tree_at']:.1f} | {s['presolve']['wall']:.1f} | {g('lp_cuts')} | {g('heur')} | {g('post')} | {g('restart')} | "
          f"{a['main']:.1f} / {a['lcg']:.1f} / {a['fj']:.1f} / {a['other_live']:.1f} / {a['dead']:.1f} |")
