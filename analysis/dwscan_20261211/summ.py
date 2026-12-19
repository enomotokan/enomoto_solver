"""DWSCAN の集計: scan_pre.jsonl (主) と scan_orig.jsonl (比べ) から、構造の段・苦手な問題との重なり・同一ブロックを表にする。

使い方: python analysis/dwscan_20261211/summ.py > analysis/dwscan_20261211/summ.txt

段 (scan.py が採った分解について。採る条件は 2 ブロック以上・非零の半分以上がブロック・最大のブロックが非零の 9 割以下):
- はっきり: つなぐ行 ≤ 10%、つなぐ列 ≤ 5%
  - 成分: つなぐ行も列もない (前処理の後で既に別々の連結成分)
  - 角型: つなぐ行だけ (つなぐ列 0)
  - 二段: つなぐ列もある
- 弱い: 採った分解はあるが上の割合を超える
- なし: 条件を満たす候補がない
苦手な問題: primal4t の 46 問 (4T で解なし 19・最適値から 10% 以上 23・0.2.1 より少し悪い 4)、rel240c の def_t4 で時間切れの問題。
根のギャップ: rel240c の def_t4 の根の下界と solu.json の値から |最適 - 根| / max(|最適|, 1)。
"""
import json, glob
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
A = HERE.parent


def load(f):
    return {json.loads(l)["problem"]: json.loads(l) for l in open(HERE / f)} if (HERE / f).exists() else {}


def tier(r):
    b = r.get("best")
    if not b:
        return "なし"
    if b["link_rows_frac"] <= 0.10 and b["link_cols_frac"] <= 0.05:
        if b["link_rows"] == 0 and b["link_cols"] == 0:
            return "はっきり:成分"
        return "はっきり:角型" if b["link_cols"] == 0 else "はっきり:二段"
    return "弱い"


PRE, ORIG = load("scan_pre.jsonl"), load("scan_orig.jsonl")
ALL = json.load(open(A / "rel240c_20261204/problems.json"))["all"]
P4 = json.load(open(A / "primal4t_20261211/problems.json"))
weak = {}
for k, v in P4.items():
    for p in v:
        weak.setdefault(p, []).append(k)
solu = json.load(open(A / "rel240c_20261204/solu.json"))
d4 = {}
for f in glob.glob(str(A / "rel240c_20261204/res_s*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["cfg"] == "def_t4":
            d4[r["problem"]] = r["result"] if isinstance(r["result"], dict) else {"status": str(r["result"])}
tlim = {p for p, x in d4.items() if x.get("status") == "time_limit"}


def rootgap(p):
    x, s = d4.get(p, {}), solu.get(p)
    if not s or s.get("kind") != "opt" or x.get("root_bound") is None:
        return None
    return abs(s["value"] - x["root_bound"]) / max(abs(s["value"]), 1.0)


def kinds(b, key):
    return ",".join(f"{k}{v:.0%}" for k, v in list(b.get(key, {}).items())[:3])


print(f"前処理の後の行列: {len(PRE)} 問、元の行列: {len(ORIG)} 問 (240 問中)。エラー: "
      f"pre {[p for p, r in PRE.items() if 'error' in r]}, orig {[p for p, r in ORIG.items() if 'error' in r]}")
for name, D in (("前処理の後", PRE), ("元", ORIG)):
    c = Counter(tier(r) for r in D.values())
    td = sorted(r.get("t_detect", 0) for r in D.values())
    print(f"\n== {name}の行列での段: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
    if td:
        print(f"   検出の秒: 中央 {td[len(td)//2]:.1f}、90% {td[int(len(td)*0.9)]:.1f}、最大 {td[-1]:.1f}、予算 (120 秒/検出器) に当たった問題 "
              f"{sum(1 for r in D.values() if r.get('budget_hit'))}")
# 前処理の後と元とで段の移り
mv = Counter((tier(ORIG[p]), tier(PRE[p])) for p in ALL if p in PRE and p in ORIG)
print("\n== 段の移り (元 → 前処理の後): " + ", ".join(f"{a}→{b} {n}" for (a, b), n in sorted(mv.items())))

print("\n== 前処理の後で「はっきり」の問題 (つなぐ行・列の割合、ブロック数、ブロックの行・列の数 (最小/中央/最大)、非零の最大ブロックの割合、"
      "同一ブロック (最大の組/組の数)、ブロックの行の型、苦手、根のギャップ)")
print("| 問題 | 段 | 検出 | ブロック | つなぐ行 | つなぐ列 | 白 | ブロックの行 | ブロックの列 | 最大ブロックの非零 | 同一 (最大/組) | ブロックの行の型 | 苦手 | 4T | 根のギャップ |")
print("|---|---|---|---:|---:|---:|---:|---|---|---:|---|---|---|---|---:|")
clear = []
for p in ALL:
    r = PRE.get(p)
    if not r or not tier(r).startswith("はっきり"):
        continue
    clear.append(p)
    b = r["best"]
    g = rootgap(p)
    st = d4.get(p, {}).get("status", "-")
    print(f"| {p} | {tier(r)[5:]} | {b['how']} | {b['nblocks']} | {b['link_rows_frac']:.1%} | {b['link_cols_frac']:.1%} | {b['white']:.2f} | "
          f"{'/'.join(map(str, b.get('blk_rows', [])))} | {'/'.join(map(str, b.get('blk_cols', [])))} | {b['nz_largest_block']:.0%} | "
          f"{b['ident_largest']}/{b['ident_groups']} | {kinds(b, 'blk_kinds')} | {','.join(weak.get(p, [])) or '-'} | {st} | "
          f"{'-' if g is None else f'{g:.1%}'} |")

print(f"\n== はっきり {len(clear)} 問と苦手な問題の重なり")
W46 = set(weak)
for nm, S in (("primal4t の 46 問", W46), ("  うち解なし 19", set(P4["nosol"])), ("  うち 10% 以上 23", set(P4["far10"])),
              ("  うち 0.2.1 より少し悪い 4", set(P4["worse021"])), ("rel240c def_t4 の時間切れ", tlim)):
    S = S & set(ALL)
    inter = sorted(S & set(clear))
    base = len(clear) / len(ALL)
    print(f"- {nm}: {len(S)} 問中 はっきり {len(inter)} ({len(inter)/max(len(S),1):.0%}、240 問全体では {base:.0%}): {', '.join(inter)}")
solved = set(ALL) - tlim - W46
print(f"- 参考: 苦手でない (46 問でも時間切れでもない) {len(solved)} 問中 はっきり {len(set(clear) & solved)}")

print("\n== 同一ブロックの多い問題 (採った分解で、同じ指紋のブロックの最大の組が 4 以上、または同じ形のブロックがブロックの半分以上)。段を問わない")
print("| 問題 | 段 | ブロック | 同一の最大の組 | 組の数 | 同じ形のブロックの数 | 上位の組 | ブロックの行の型 | 苦手 | 4T |")
print("|---|---|---:|---:|---:|---:|---|---|---|---|")
for p in ALL:
    r = PRE.get(p)
    if not r or not r.get("best"):
        continue
    b = r["best"]
    if b["ident_largest"] >= 4 or (b["nblocks"] >= 2 and b["ident_blocks"] >= 0.5 * b["nblocks"]):
        print(f"| {p} | {tier(r)} | {b['nblocks']} | {b['ident_largest']} | {b['ident_groups']} | {b['ident_blocks']} | {b['ident_top']} | "
              f"{kinds(b, 'blk_kinds')} | {','.join(weak.get(p, [])) or '-'} | {d4.get(p, {}).get('status', '-')} |")

print("\n== 苦手な 46 問の段の一覧 (前処理の後 / 元)")
for p in sorted(W46):
    r, o = PRE.get(p, {}), ORIG.get(p, {})
    b = r.get("best") or {}
    print(f"- {p} ({','.join(weak[p])}): {tier(r) if r else '-'} / {tier(o) if o else '-'}"
          + (f"  [{b['how']}, {b['nblocks']} ブロック, つなぐ行 {b['link_rows_frac']:.1%}, 列 {b['link_cols_frac']:.1%}, 同一 {b['ident_largest']}, "
             f"型 {kinds(b, 'blk_kinds')}]" if b else ""))

# DW が下界を上げる見込みのある「有望」の絞り込み (文献 lit.md の 6 節): はっきりのうち
#  (1) ブロックが小さすぎない (ブロックの行の中央値 ≥ 5。1〜2 行のブロックは凸包が LP とほぼ同じ)
#  (2) ブロックの行にナップサック型 (knapsack・intlinear・mixed) が 30% 以上 (集合分割・varbound・連続だけのブロックは上がりにくい)
#  (3) 根のギャップが 5% 以上、または最適値が分からない (下界を上げる余地がある)
KN = ("knapsack", "intlinear", "mixed")
print("\n== 有望 (はっきり ∧ ブロックの行の中央値 ≥ 5 ∧ ナップサック型の行 ≥ 30% ∧ 根のギャップ ≥ 5% か不明)")
print("| 問題 | 段 | ブロック | ブロックの行 (中央) | ナップサック型 | 同一 (最大/組) | 根のギャップ | 苦手 | 4T |")
print("|---|---|---:|---:|---:|---|---:|---|---|")
prom = []
for p in clear:
    b = PRE[p]["best"]
    kn = sum(v for k, v in b.get("blk_kinds", {}).items() if k.startswith(KN))
    g = rootgap(p)
    if b["blk_rows"][1] >= 5 and kn >= 0.3 and (g is None or g >= 0.05):
        prom.append(p)
        print(f"| {p} | {tier(PRE[p])[5:]} | {b['nblocks']} | {b['blk_rows'][1]} | {kn:.0%} | {b['ident_largest']}/{b['ident_groups']} | "
              f"{'-' if g is None else f'{g:.1%}'} | {','.join(weak.get(p, [])) or '-'} | {d4.get(p, {}).get('status', '-')} |")
print(f"有望 {len(prom)} 問。うち苦手 (46 問) {len(set(prom) & W46)}: {', '.join(sorted(set(prom) & W46))}; "
      f"時間切れ {len(set(prom) & tlim)}: {', '.join(sorted(set(prom) & tlim))}")
