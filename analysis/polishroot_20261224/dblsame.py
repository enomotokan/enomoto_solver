"""LCGBANK_DBL で配り方が変わった組を探す: python dblsame.py res.jsonl 基準の札 札 [作業表の出力.json 秒]
時計は仕事量で数えるので、道筋が同じなら `LCGBANK: q` の行の LCG の秒の列が (時間切れで短くなる分を除いて) 同じになる。
変わった組・同じ組の比 (秒 + 1 の幾何平均) を分けて出す。同じ組の比は計測の揺れの大きさ。"""
import gzip, json, math, re, sys
R = re.compile(r"LCGBANK: q .*?LCG for ([\d.]+)s \(bank .*?hit (\w+)")
A, B = sys.argv[2:4]
D = {(r["problem"], r["seed"], r["th"], r["tag"]): r for r in map(json.loads, open(sys.argv[1]))}
def seq(k, g):
    p, s, t = k
    return [(m[1], m[2]) for l in gzip.open(f"logs/{g}_{p}_t{t}_s{s}.log.gz", "rt", errors="replace") if (m := R.search(l))]
G = {"変": [], "同": []}
for k in dict.fromkeys(k[:3] for k in D):
    if (*k, A) not in D or (*k, B) not in D: continue
    a, b = seq(k, A), seq(k, B); n = min(len(a), len(b)); x, y = D[*k, A]["result"], D[*k, B]["result"]
    cut = "time_limit" in (x["status"], y["status"])
    same = a[:n] == b[:n] if cut else a == b
    r = ((y.get("time") or 0) + 1) / ((x.get("time") or 0) + 1); G["同" if same else "変"].append((k, r, len(a)))
    if not same:
        ms = [sum(float(u) for u, h in q if h == "false") for q in (a, b)]
        print(f"変 {k[0]:22} s{k[1]} T{k[2]} {x['status']}/{y['status']} 秒 {x.get('time') or 0:.1f} → {y.get('time') or 0:.1f} 節 {x.get('nodes')} → {y.get('nodes')} 空振り {ms[0]:.2f} → {ms[1]:.2f} 値 {x.get('objective')} / {y.get('objective')} 界 {x.get('bound')} / {y.get('bound')}")
for n, v in G.items():
    if v: print(f"{n}: {len(v)} 組 (うち LCGBANK が働いた {sum(c > 0 for *_, c in v)} 組) 比 {math.exp(sum(math.log(r) for _, r, _ in v) / len(v)):.3f}")
if len(sys.argv) > 5:
    tl = float(sys.argv[5]); f = "d"
    J = [[p, s, tl, t, g + "s", D[p, s, t, g]["env"]] for (p, s, t), *_ in G["変"] for g in (A, B)]
    json.dump(J, open(sys.argv[4], "w")); print("作業表", len(J), "行")
