"""段階 1 の集計 (python summ.py > summ.txt): res_s*.jsonl の `INCSRC` の行から、連続列の割合の区分ごとに
暫定解の出どころ (FJ・Local-MIP・前処理の中の早い解・ほか) の回数と、既知の最適値との差 (primal gap) を数える。

- 連続列の割合 = 前処理の後の自由な列 (下限 < 上限) のうち連続の列の割合 (最初の回の `INCSRC prob`)。目的の |c| のうち連続の列の割合も出す。
- primal gap = |z - opt| / max(|z|, |opt|) (両方 0 なら 0、符号が違えば 1)。既知の最適値は solu.json の kind = opt / best のもの。
- 出どころの組: FJ (名前に "feasibility jump"・"FJ")、LM (名前に "Local-MIP")、PRE (前処理の中の早い FJ/Local-MIP・TPRE の開始解)、
  ほか (RENS・ダイブ・丸め・木・LP の解など)。再スタートの前の暫定解を開始解にしたもの ("start (restart)") は数えない。
- 生の値 = ヒューリスティクスが出した値 (oneopt・twoopt・整数を固定した LP の前)、磨いた値 = 暫定解になった値。
"""
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SOLU = {}
for f in ["analysis/protoscreen_20261124/solu.json", "analysis/combo2_20261125/s2/solu.json"]:
    for k, v in json.loads((REPO / f).read_text()).items():
        val = v["value"] if isinstance(v, dict) else v
        kind = v.get("kind", "opt") if isinstance(v, dict) else "opt"
        if val is not None and kind in ("opt", "best"):
            SOLU[k] = float(val)

BINS = [(-1e-12, 1e-12, "0"), (1e-12, 0.25, "(0, .25]"), (0.25, 0.5, "(.25, .5]"), (0.5, 0.75, "(.5, .75]"), (0.75, 1.0 + 1e-12, "(.75, 1]")]


def fam(label):
    if label.startswith("start (restart)"):
        return None
    if label.startswith("start (presolve)"):
        return "PRE"
    if "Local-MIP" in label:
        return "LM"
    if "feasibility jump" in label or re.search(r"\bFJ\b", label):
        return "FJ"
    return "OTH"


def pgap(z, opt):
    if z is None or opt is None:
        return None
    if abs(z) < 1e-9 and abs(opt) < 1e-9:
        return 0.0
    if z * opt < 0:
        return 1.0
    return abs(z - opt) / max(abs(z), abs(opt))


def load():
    rows = []
    for f in sorted(HERE.glob("res_s*.jsonl")):
        for l in f.read_text().splitlines():
            rows.append(json.loads(l))
    return rows


def parse(r):
    prob = None
    incs = []
    for l in r["incsrc"]:
        t = l.split("\t")
        if t[0] == "INCSRC prob" and prob is None:
            n, m, free, ncont, cc, ci, objf, nnzf, rs = t[1:]
            prob = {"free": int(free), "ncont": int(ncont), "objf": float(objf), "nnzf": float(nnzf), "cc": int(cc), "ci": int(ci)}
        elif t[0] == "INCSRC inc":
            label, raw, fin, sec, nodes, rs, other = t[1:]
            incs.append({"label": label, "fam": fam(label), "raw": float(raw), "fin": float(fin), "t": float(sec), "rs": int(rs)})
    return prob, incs


def binof(x):
    for lo, hi, name in BINS:
        if lo < x <= hi or (name == "0" and abs(x) <= 1e-12):
            return name
    return "?"


def fmt(v):
    return "-" if v is None else f"{v:.3f}"


def mean(v):
    v = [x for x in v if x is not None]
    return (sum(v) / len(v), len(v)) if v else (None, 0)


def main():
    rows = load()
    labels = defaultdict(int)
    per = []
    for r in rows:
        prob, incs = parse(r)
        if prob is None or r["result"] is None:
            continue
        p = r["problem"]
        opt = SOLU.get(p)
        res = r["result"]
        # 向きの確かめ: 最後の暫定解の磨いた値と答えの目的値
        if incs and res.get("objective") is not None and opt is not None:
            last = incs[-1]["fin"]
            if abs(last - res["objective"]) > 1e-6 * max(1.0, abs(last)) and abs(last + res["objective"]) <= 1e-6 * max(1.0, abs(last)):
                for e in incs:
                    e["raw"], e["fin"] = -e["raw"], -e["fin"]
        for e in incs:
            labels[e["label"]] += 1
        cf = prob["ncont"] / prob["free"] if prob["free"] else 0.0
        d = {"p": p, "th": r["threads"], "cf": cf, "objf": prob["objf"], "opt": opt, "incs": incs, "final": res.get("objective"),
             "status": res.get("status")}
        first = next((e for e in incs if e["fam"] is not None), None)
        d["first_fam"] = first["fam"] if first else None
        d["first_gap"] = pgap(first["fin"], opt) if first else None
        for f in ("FJ", "LM", "PRE", "OTH"):
            es = [e for e in incs if e["fam"] == f]
            d[f] = len(es)
            # その組が暫定解にした値のうち最良 (最小化に直して比べる: 磨いた値と最適値の差で選ぶ)
            if es and opt is not None:
                b = min(es, key=lambda e: pgap(e["fin"], opt))
                d[f + "_fin"] = pgap(b["fin"], opt)
                d[f + "_raw"] = pgap(b["raw"], opt)
            else:
                d[f + "_fin"] = d[f + "_raw"] = None
        d["final_gap"] = pgap(d["final"], opt) if d["final"] is not None else None
        per.append(d)

    out = []
    out.append(f"回 {len(per)} (問題 {len({d['p'] for d in per})})、既知の最適値あり {sum(d['opt'] is not None for d in per)}")
    out.append("")
    out.append("## 出どころの名前ごとの暫定解の更新の回数 (全部の回)")
    for k, v in sorted(labels.items(), key=lambda kv: -kv[1]):
        out.append(f"  {v:5d}  {k}  [{fam(k)}]")
    for th in (1, 4):
        out.append("")
        out.append(f"## {th} スレッド: 連続列の割合の区分ごと")
        out.append("区分 | 回 | 解あり | 最初の解の出どころ FJ/LM/PRE/OTH | FJ が暫定解 (回) gap 生→磨き | LM が暫定解 (回) gap 生→磨き | PRE (回) gap 生→磨き | ほか (回) gap | 最初の解の gap | 最後の gap")
        for _, _, name in BINS:
            ds = [d for d in per if d["th"] == th and binof(d["cf"]) == name and d["opt"] is not None]
            if not ds:
                continue
            fc = defaultdict(int)
            for d in ds:
                fc[d["first_fam"]] += 1
            cols = [name, str(len(ds)), str(sum(bool(d["incs"]) for d in ds)), "/".join(str(fc[f]) for f in ("FJ", "LM", "PRE", "OTH"))]
            for f in ("FJ", "LM", "PRE"):
                n = sum(d[f] > 0 for d in ds)
                a, _ = mean([d[f + "_raw"] for d in ds])
                b, _ = mean([d[f + "_fin"] for d in ds])
                cols.append(f"{n} {fmt(a)}→{fmt(b)}")
            n = sum(d["OTH"] > 0 for d in ds)
            b, _ = mean([d["OTH_fin"] for d in ds])
            cols.append(f"{n} {fmt(b)}")
            cols.append(fmt(mean([d["first_gap"] for d in ds])[0]))
            cols.append(fmt(mean([d["final_gap"] for d in ds])[0]))
            out.append(" | ".join(cols))
    # FJ・LM・PRE の解とほかの解を同じ回で比べる
    for th in (1, 4):
        out.append("")
        out.append(f"## {th} スレッド: FJ・LM・PRE の最良の解 (磨いた後) と、同じ回のほかの出どころの最良の解の比べ (両方ある回)")
        out.append("区分 | 回 | FJ/LM/PRE の方が良い | 同じ | ほかの方が良い | 平均 gap FJ/LM/PRE | 平均 gap ほか")
        for _, _, name in BINS:
            ds = [d for d in per if d["th"] == th and binof(d["cf"]) == name and d["opt"] is not None]
            pairs = []
            for d in ds:
                ls = [d[f + "_fin"] for f in ("FJ", "LM", "PRE") if d[f + "_fin"] is not None]
                if ls and d["OTH_fin"] is not None:
                    pairs.append((min(ls), d["OTH_fin"]))
            if not pairs:
                continue
            w = sum(a < b - 1e-9 for a, b in pairs)
            e = sum(abs(a - b) <= 1e-9 for a, b in pairs)
            out.append(f"{name} | {len(pairs)} | {w} | {e} | {len(pairs) - w - e} | {fmt(mean([a for a, _ in pairs])[0])} | {fmt(mean([b for _, b in pairs])[0])}")
    # 連続の多い問題の一覧
    out.append("")
    out.append("## 連続列の割合 > 0.5 の回の一覧 (問題・スレッド・連続列の割合・目的の |c| の連続の割合・出どころごとの最良 gap (生→磨き)・最後の gap)")
    for d in sorted(per, key=lambda d: (-d["cf"], d["p"], d["th"])):
        if d["cf"] <= 0.5 or d["opt"] is None:
            continue
        parts = []
        for f in ("FJ", "LM", "PRE", "OTH"):
            if d[f]:
                parts.append(f"{f} {fmt(d[f + '_raw'])}→{fmt(d[f + '_fin'])}" if f != "OTH" else f"OTH {fmt(d['OTH_fin'])}")
        out.append(f"  {d['p']} {d['th']}T cf {d['cf']:.3f} objf {d['objf']:.3f} | {', '.join(parts) or '解なし'} | 最後 {fmt(d['final_gap'])}")
    print("\n".join(out))


if __name__ == "__main__":
    main()
