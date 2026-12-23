"""天井: ログの「sub-MIP: F free columns of N ... Ss ... TICKS ...」から、外側のサブ MIP の時間・手間と固定列の割合を集計する。python3 ceil_ana.py res.jsonl ログの置き場 札
時間の列は同じ走りの中の比だけに使う (3 本並列の走り)。手間は src/ticks.rs の重み (1 手間 ≒ 1 ns)。"""
import gzip, json, math, re, sys
W = dict(lp=3.48, prop=5.55, sep=31.7, pre=84.0, heur=16.6, node=235.0, lpit=9063.0, lu=2.11, lum=2.11)
X = re.compile(r"MIP:   sub-MIP: (\d+) free columns of (\d+), status (\w+), nodes (\d+), objective (\S+), bound \S+, ([\d.]+)s, (\d+) LP iterations, TICKS cpu ([\d.]+) (.*)")
def main():
    rows = []
    for r in map(json.loads, open(sys.argv[1])):
        if r["tag"] != sys.argv[3]: continue
        t = r["result"].get("time") or r["wall"]; S = []
        for l in gzip.open(f"{sys.argv[2]}/{r['tag']}_{r['problem']}_s{r['seed']}_t{r['threads']}.log.gz", "rt", errors="replace"):
            m = X.match(l)
            if m:
                k = re.findall(r"([a-z]+) (\d+)", m[9]); tk = {a: W[a] * int(b) * 1e-9 for a, b in k if a in W}
                S.append((int(m[1]), int(m[2]), float(m[6]), sum(tk.values()), tk))
        s = sum(x[2] for x in S); fx = sum(x[2] * (1 - x[0] / x[1]) for x in S)
        big = sum(x[2] for x in S if x[0] < 0.5 * x[1])
        tt = sum(x[3] for x in S); parts = {k: sum(x[4].get(k, 0) for x in S) for k in W}
        rows.append((s / t, r["problem"], t, len(S), s, fx / s if s else 0, big / t, tt / s if s else 0, {k: v / tt for k, v in parts.items()} if tt else {}))
    print("| 問題 | 全体 秒 | 本数 | サブ MIP 秒 | 全体比 | 固定の割合 (時間の重み) | 固定が半分以上の分 / 全体 | 手間の秒 / 壁の秒 | 手間の内訳 lp+lpit / lu / prop / sep / pre / node |\n|---|---|---|---|---|---|---|---|---|")
    for f, p, t, n, s, fx, b, tr, k in sorted(rows, reverse=True):
        g = lambda *a: f"{sum(k.get(x, 0) for x in a):.2f}"
        print(f"| {p} | {t:.1f} | {n} | {s:.2f} | {f:.2f} | {fx:.2f} | {b:.2f} | {tr:.2f} | {g('lp','lpit')} / {g('lu','lum')} / {g('prop')} / {g('sep')} / {g('pre')} / {g('node')} |")
    print(f"\n全体比の平均 {sum(r[0] for r in rows)/len(rows):.3f}、固定が半分以上の分の平均 {sum(r[6] for r in rows)/len(rows):.3f}、サブ MIP が全部 0 秒になったときの (秒+10) の比 {math.exp(sum(math.log((r[2]-r[4]+10)/(r[2]+10)) for r in rows)/len(rows)):.3f}、固定の割合の分だけ減ったとき {math.exp(sum(math.log((r[2]-r[4]*r[5]+10)/(r[2]+10)) for r in rows)/len(rows)):.3f} ({len(rows)} 問)")

if __name__ == "__main__": main()
