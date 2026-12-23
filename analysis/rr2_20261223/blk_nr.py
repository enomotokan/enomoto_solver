# nr (ENOMOTO_MIP_RSTPREV=nr) が根の再スタートを実際に止めた組を、rr2_20261223 の全部の結果から集める (README 8.5 節)。
# 止めた = nr の腕のログの `MIP: RSTPREV` の行で n と r が真。比べる腕は、同じ結果ファイル群の中で RSTPREV を外した env が同じ・種・スレッド・版が同じ行。
import json, gzip, glob, os, math
D = os.path.dirname(os.path.abspath(__file__))
rows = []
for f in sorted(glob.glob(f"{D}/res_*.jsonl")):
    for l in open(f):
        r = json.loads(l); r["_f"] = os.path.basename(f); rows.append(r)
def key(r, drop):
    e = {k: v for k, v in (r.get("env") or {}).items() if k != drop}
    return (r["problem"], r["seed"], r.get("threads", 1), r.get("src"), json.dumps(e, sort_keys=True))
base = {}
for r in rows:
    if "ENOMOTO_MIP_RSTPREV" not in (r.get("env") or {}): base.setdefault(key(r, None), r)
def blocks(r):
    f = f"{D}/logs/{r['tag']}_{r['problem']}_s{r['seed']}_ours.log.gz"
    if not os.path.exists(f): return None
    L = [l for l in gzip.open(f, "rt", errors="replace") if "MIP: RSTPREV" in l]
    return sum(1 for l in L if "-> block" in l and "n true" in l and "r true" in l), len(L)
out = []
seen = set()
for r in rows:
    if (r.get("env") or {}).get("ENOMOTO_MIP_RSTPREV") != "nr": continue
    b = blocks(r)
    if not b or b[0] == 0: continue
    k = key(r, "ENOMOTO_MIP_RSTPREV"); d = base.get(k)
    sig = (r["problem"], r["seed"], r.get("threads", 1), r.get("src"), r["tag"])
    if sig in seen: continue
    seen.add(sig)
    out.append((r, d, b))
print("| 問題 | 種 | スレッド | 版 | 腕 (nr / 比べ) | 止め / 判定 | 比べの秒 | nr の秒 | 比 (t+10) | 出典 |")
print("|---|---|---|---|---|---|---|---|---|---|")
lr = []
for r, d, b in sorted(out, key=lambda x: (x[0]["problem"], x[0].get("threads", 1), x[0]["seed"], x[0].get("src"))):
    t = r["result"]["time"]; td = d["result"]["time"] if d else None
    rt = f"{(t+10)/(td+10):.3f}" if d else "—"
    if d: lr.append(math.log((t+10)/(td+10)))
    st = lambda x: f"{x['result']['time']:.1f}" + ("" if x["result"]["status"] == "optimal" else " (時間切れ)")
    print(f"| {r['problem']} | {r['seed']} | {r.get('threads',1)}T | {r.get('src')} | {r['tag']} / {d['tag'] if d else '—'} | {b[0]} / {b[1]} | {st(d) if d else '—'} | {st(r)} | {rt} | {r['_f']} |")
print(f"\n組 {len(out)}、比べのある組 {len(lr)}、比 {math.exp(sum(lr)/len(lr)):.3f}")
