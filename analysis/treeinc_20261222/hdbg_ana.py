#!/usr/bin/env python3
"""treeinc B: hdbg.py の出力 (logs/hdbg/) から、HiGHS の主の MIP のサブ MIP を 1 回ずつ並べ、最適値を見つけた回を印す。

最適値を見つけた回 = 表示の行 (`L`) のうち値が最適値に一致する最初の行と、秒が 0.1 秒以内で合う improved 1 の回。
highspy の 66 組の計測 (find.json) と、L の行のノード・秒が合うかも出す (同じ道筋かの確かめ)。
  python3 hdbg_ana.py   → submip_highs.md
"""
import gzip, json, re, statistics
from pathlib import Path

D = Path(__file__).resolve().parent
ROW = re.compile(r"^ ?([A-Za-z]?)\s+(\d+)\s+(\d+)\s+(\d+)\s+([0-9.]+)%\s+(\S+)\s+(\S+)\s+(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([0-9.]+[km]?)\s+([0-9.]+)s\s*$")
FIND = {(x["problem"], x["seed"]): x for x in json.load(open(D / "find.json"))}
KEYS = "call node t dt fixrate ncol nint nrow fixed fixedint maxnodes status subnodes sublpit sol ub_before ub_after improved".split()


def close(a, b):
    return abs(a - b) <= 1e-6 * max(1.0, abs(b)) + 1e-9


def parse_err(txt):
    out = []
    for l in txt.splitlines():
        if not l.startswith("SUBMIPDBG"): continue
        w = l.split()
        if w[2] == "infeasible-at-root":
            out.append({"tag": w[1], "rootinf": True, "node": int(w[4]), "t": float(w[6]), "fixrate": float(w[8])}); continue
        d = {"tag": w[1], "rootinf": False}
        for i in range(2, len(w) - 1, 2):
            k, v = w[i], w[i + 1]
            try: d[k] = int(v)
            except ValueError: d[k] = float(v)
        out.append(d)
    return out


def main():
    md = ["# HiGHS 1.16.1 の主の MIP のサブ MIP (診断入りの CLI、hdbg.py)", "",
          "固定率は HiGHS の数え方 (整数列と連続列を合わせた中の固定の割合)。秒は HiGHS の時計。", "",
          "| 問題 | 種 | highspy の見つけ (手段・ノード・秒) | 同じ道筋 (L 行) | 回数 RINS/RENS/rRC (根で 1 ノード以下で実行不能) | 木の中の回数 | 1 回の秒の中央値 (最大) | サブ MIP のノードの中央値 | 固定率の中央値 | 改善 | 最適を見つけた回 |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    detail = []
    for fe in sorted((D / "logs" / "hdbg").glob("*.err.gz")):
        name = fe.name[:-len(".err.gz")]
        p, s = name.rsplit("_s", 1); s = int(s)
        f = FIND[(p, s)]; opt = f["opt"]
        out = gzip.open(fe.with_name(name + ".out.gz"), "rt").read()
        calls = parse_err(gzip.open(fe, "rt").read())
        rows = [m for m in map(ROW.match, out.splitlines()) if m]
        lrows = [(int(m[2]), float(m[13]), m[7]) for m in rows if m[1] == "L"]
        hf = (f.get("highs") or {}).get("find") or {}
        hit = None
        for m in rows:
            try: v = float(m[7])
            except ValueError: continue
            if close(v, opt): hit = (m[1], int(m[2]), float(m[13])); break
        same = "-" if not hf.get("t") else f"分かれた (打ち切りまでに最適値なし、L 行 {len(lrows)})"
        if hf.get("t") and hit:
            # 1T の HiGHS は秒以外は決定的: ノードが同じなら同じ道筋 (秒は CLI の方が速い)
            same = f"一致 ({hit[2]:.0f} 秒)" if hit[1] == hf.get("node") else f"違う ({hit[1]}・{hit[2]:.0f} 秒)"
        full = [c for c in calls if not c["rootinf"]]
        cnt = {t: sum(1 for c in calls if c["tag"] == t) for t in ("RINS", "RENS", "rRC")}
        ri = sum(1 for c in calls if c["rootinf"])
        intree = sum(1 for c in calls if c["node"] > 0)
        dts = [c["dt"] for c in full] or [0]
        sn = [c["subnodes"] for c in full] or [0]
        fr = [c["fixrate"] for c in calls] or [0]
        imp = sum(1 for c in full if c["improved"])
        found = "-"
        if hit and hit[0] == "L":
            cand = [c for c in full if c["improved"] and abs(c["t"] - hit[2]) <= 0.15]
            if cand:
                c = cand[0]
                k = sum(1 for x in calls[:calls.index(c) + 1] if x["tag"] == c["tag"])
                found = (f"{c['tag']} {k} 回目 (ノード {c['node']}・{c['t']:.0f} 秒・{c['dt']:.1f} 秒・固定率 {c['fixrate']:.2f} (整数列 {c['fixedint']}/{c['nint']})・"
                         f"サブ MIP {c['subnodes']} ノード/上限 {c['maxnodes']}・状態 {c['status']})")
        elif hit:
            found = f"{hit[0]} (サブ MIP でない、ノード {hit[1]}・{hit[2]:.0f} 秒)"
        hs = f"{hf.get('how')}・{hf.get('node')}・{hf['t']:.0f}" if hf.get("t") else "見つけず"
        md.append(f"| {p} | {s} | {hs} | {same} | {cnt['RINS']}/{cnt['RENS']}/{cnt['rRC']} ({ri}) | {intree} | {statistics.median(dts):.1f} ({max(dts):.1f}) | {statistics.median(sn):.0f} | {statistics.median(fr):.2f} | {imp} | {found} |")
        detail.append((p, s, calls))
    md += ["", "## 1 回ずつ", ""]
    for p, s, calls in detail:
        md.append(f"### {p} 種 {s}")
        md.append("")
        md.append("| 近傍 | 主のノード | 秒 | この回の秒 | 固定率 | 固定した整数列/整数列 | 上限ノード | 状態 | サブ MIP のノード | LP 反復 | 改善 |")
        md.append("|---|---|---|---|---|---|---|---|---|---|---|")
        for c in calls:
            if c["rootinf"]:
                md.append(f"| {c['tag']} | {c['node']} | {c['t']:.1f} | | {c['fixrate']:.2f} | | | 根で実行不能 | ≤1 | | |"); continue
            md.append(f"| {c['tag']} | {c['node']} | {c['t']:.1f} | {c['dt']:.2f} | {c['fixrate']:.2f} | {c['fixedint']}/{c['nint']} | {c['maxnodes']} | {c['status']} | {c['subnodes']} | {c['sublpit']} | {c['improved']} |")
        md.append("")
    (D / "submip_highs.md").write_text("\n".join(md).rstrip("\n") + "\n")
    print("\n".join(md[:22]))


if __name__ == "__main__":
    main()
