"""LPCONF の集計: python3 summ.py res.jsonl [弱|P58]"""
import json, sys
from run import M, P58, WEAK
S = {}
for l in open(M / "scripts/miplib2017-v31.solu"):
    t = l.split()
    if len(t) > 2 and t[0] in ("=opt=", "=best="): S[t[1]] = float(t[2])
R = {r["p"]: r for r in map(json.loads, open(sys.argv[1]))}
hit = {}; bad = []
print("| 問題 | 止まり | 下界 | 最適値 | 残りのギャップ | 2 本以上 (うち 2 文字) | 1 本 | 長さ | 違反/長さ | M | S | A | O | 作る手間/1 周 | 前の 1 周の伸び |"); print("|" + "---|" * 15)
for g, P in (("P58", P58), ("弱", WEAK)):
    for p in P:
        r = R.get(p)
        if not r: print(f"| {p} | まだ |"); continue
        a = {x["arm"]: x for x in r["arms"]}
        if "root" not in a: print(f"| {p} | 根のループまで来ない ({r['tail'][-1][:60] if r['tail'] else r['rc']}) |"); continue
        o = a["root"]; sg = o["sign"]; opt = S.get(p); gap = sg * (opt - o["z"]) if opt is not None else None
        def cl(k):
            x = a.get(k)
            if x is None: return None
            if x.get("closed") or x.get("end") == "infeasible": return 100.0 if k == "O" else float("nan")
            if not x["z"]: return 0.0
            z = x["z"][-1]
            if opt is not None and sg * (z - opt) > 1e-6 * max(1, abs(opt)) and k != "O": bad.append((p, k, z, opt))
            return 100 * min(sg * (z - o["z"]), gap) / gap if gap and gap > 1e-6 * max(1, abs(opt)) else 0.0
        c = {k: cl(k) for k in "MSAO"}; m = a.get("M", {}); tk = o["loop_tk"] / max(1, o["rounds"])
        # 根で暫定解の打ち切り値に届いたもの (gt2 は暫定解が最適で O が閉じただけ) と、独立な部分の値が下界に入っていないものは数えない
        if ((c["M"] or 0) >= 1 or (c["O"] or 0) >= 1) and o["stop"] != "gap_closed" and p not in ("mzzv42z", "gt2"): hit.setdefault(g, []).append(p)
        f = lambda v: "–" if v is None else f"{v:.2f}%"
        cc = m.get("cuts", [0, 0])
        print(f"| {p} | {o['stop']} | {o['z']:.6g} | {opt if opt is None else format(opt, '.6g')} | {f(None if gap is None else 100 * gap / max(1, abs(opt)))} | {cc[1]} ({m.get('len2', [0, 0])[1]}) | {cc[0]} | {m.get('len', [0, 0])[1]:.0f} | {m.get('viol_per_len', [0, 0])[1]:.3f} | {f(c['M'])}{'*' if m.get('end') == 'time' or m.get('timeout') else ''} | {f(c['S'])} | {f(c['A'])} | {f(c['O'])} | {m.get('sep_tk', 0) / max(tk, 1):.1f} | {100 * o['last_gain'] / gap if gap else 0:.3f}% |")
print("\n* は時間切れを含む。1% 以上閉じた問題:", {g: (len(v), v) for g, v in hit.items()}, "最適値を超えた:", bad)
