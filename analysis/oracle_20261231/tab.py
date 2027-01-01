"""途中・終わりの表: python3 tab.py [opt|def]。閉じた割合 = (終わりの下界 − 根の LP) / (最適 − 根の LP)。根の LP は当方のこの走の値。旧 = rel240g の 4T 2 並びの同じ割合。
届 = 終わりの下界が最適値の 1e-4 以内。固定% は根の終わり (SHRINK root end、最後の求解) の整数列の割合。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; arm = sys.argv[1] if len(sys.argv) > 1 else "opt"
I = json.load(open(D / "groups.json"))["info"]; T = json.load(open(D / "types.json"))
def cl(b, lp, o):
    if b is None or lp is None or abs(b) > 1e29: return None
    return 1.0 if abs(o - lp) < 1e-9 * max(1, abs(o)) else max(-9.99, 1 - (o - b) / (o - lp))
f = lambda c: "—" if c is None else f"{100 * c:.0f}"
print("| 問題 | 組 | 型 | mode | 結果 | 秒 | 終わりの下界 | 最適 | 閉% | 旧の閉% | 届 | ノード | 再スタート | 固定% (根の終わり) |\n|" + "---|" * 14)
for r in map(json.loads, open(D / "res.jsonl")):
    if r["arm"] != arm: continue
    p, x = r["problem"], r["result"]; o = I[p]["opt"]; lp = x.get("root_lp_value"); b = x.get("bound")
    L = gzip.open(D / "logs" / f"{arm}_{p}.log.gz", "rt", errors="replace").read().splitlines()
    rs = [l for l in L if re.match(r"MIP: restart \d+ \(", l)]; sh = [m for l in L if (m := re.search(r"SHRINK root end: restart (\d+), t ([\d.]+)s.*fixed integer columns (\d+), free columns (\d+) of (\d+)", l))]
    fx = "→".join(f"{100 * int(m[3]) / max(1, int(m[5])):.0f}" for m in sh) or "—"
    hit = "届" if b is not None and abs(b - o) <= 1.001e-4 * max(1, abs(o)) else ""
    print(f"| {p} | {r['group']} | {T.get(p, '—')} | {r['mode']} | {x['status']} | {x.get('time') or 0:.0f} | {b if b is None else format(b, '.7g')} | {o:.7g} | {f(cl(b, lp, o))} | {'/'.join(f(cl(a[3], lp, o)) if a[0] != 'optimal' else '解' for a in I[p]['old'])} | {hit} | {x.get('nodes')} | {len(rs)} | {fx} |")
    if "-v" in sys.argv: [print("   ", l[:230]) for l in rs]
