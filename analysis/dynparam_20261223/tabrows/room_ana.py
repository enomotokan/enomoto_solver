"""候補 Z の余地の見積り: python3 room_ana.py。上限を半分にしたら切られるラウンドと、根の tableau の手間の大きさ (tabrows/res_cnt*.jsonl と logs/Zcnt_*)。
手間の時計は 1 ≒ 1 ns。無駄 = そのラウンドの後ろの区切りのうち、その問題の根で 1 本も採られなかった区切りに払った手間 (事後に見た上限)。"""
import glob, gzip, json
T = {r["problem"]: r["result"] for f in glob.glob("tabrows/res_cnt*.jsonl") for r in map(json.loads, open(f))}
out = []; W = N = 0
for p, r in T.items():
    n = h = hb = 0; w = [0.0] * 8; add = [0] * 9
    for l in gzip.open(f"logs/Zcnt_{p}_s1_ours.log.gz", "rt", errors="replace"):
        if l.startswith("TABROWS {"):
            d = json.loads(l[8:]); n += 1; h += d["avail"] > d["limit"] // 2; hb += d["used"] > d["limit"] // 2
            w = [a + b for a, b in zip(w, d["work"])]
        elif l.startswith("TABADD {"): add = [a + b for a, b in zip(add, json.loads(l[7:])["n"])]
    ws = sum(x for x, a in zip(w, add[1:]) if a == 0) / 1e9; W += sum(w) / 1e9; N += ws
    back = sum(add[5:]); out.append((p, n, h, hb, sum(add[1:]), back, sum(w) / 1e9, sum(w[4:]) / 1e9, ws, r["time"]))
print("| 問題 | 分離 | 半分で切られる | うち実際に半分より多く使った | 採れた tab | うち後ろ半分 | tab の手間 (秒) | 後ろ半分の手間 | 無駄 | 全体の秒 |\n" + "|---" * 10 + "|")
for o in sorted(out, key=lambda o: -o[3] / max(o[1], 1)):
    if o[3] or o[8] > .1 or o[6] > .5: print("| " + " | ".join(f"{x:.2f}" if isinstance(x, float) else str(x) for x in o) + " |")
print(f"\n半分より多く使ったラウンドのある問題 {sum(o[3]>0 for o in out)}、tab の手間の計 {W:.1f} 秒、無駄の計 {N:.1f} 秒、全体 {sum(o[9] for o in out):.0f} 秒")
