"""天井を入り口の種類ごとに: ログのサブ MIP の行の後で最初に出る名札の行 (root heuristic X / ALNS-CP の腕 / 木の暫定解の札など) で分ける。
python3 ceil_label.py res.jsonl ログの置き場 札。どの行にも当てはまらないものは「不明」。時間は (サブ MIP の秒 / その問題の全体の秒) の問題の平均。"""
import gzip, json, re, sys
from collections import Counter, defaultdict
from ceil_ana import W, X
A = [(re.compile(r"MIP: root heuristic (.+?): (?:found|none|not|skipped)"), "根 "), (re.compile(r"MIP:   ALNS-CP tid \d+ (\S+) d "), "木 ALNS-CP "),
     (re.compile(r"MIP: (VB01) on"), "前処理 "), (re.compile(r"MIP: (?:node heuristic|tree heuristic|heuristic) (.+?): "), "木 ")]
n = Counter(); sec = defaultdict(float); share = defaultdict(float); fx = defaultdict(float); tick = defaultdict(float); node = defaultdict(float); prob = defaultdict(set); unk = Counter(); Q = 0
for r in map(json.loads, open(sys.argv[1])):
    if r["tag"] != sys.argv[3]: continue
    Q += 1; t = r["result"].get("time") or r["wall"]; pend = []
    def flush(lab):
        for f, N, s, tk in pend:
            n[lab] += 1; sec[lab] += s; share[lab] += s / t; fx[lab] += s * (1 - f / N); tick[lab] += sum(tk.values()); node[lab] += tk.get("node", 0); prob[lab].add(r["problem"])
        pend.clear()
    for l in gzip.open(f"{sys.argv[2]}/{r['tag']}_{r['problem']}_s{r['seed']}_t{r['threads']}.log.gz", "rt", errors="replace"):
        m = X.match(l)
        if m:
            if pend: flush("続けて出たもの (名札なし)")
            pend.append((int(m[1]), int(m[2]), float(m[6]), {a: W[a] * int(b) * 1e-9 for a, b in re.findall(r"([a-z]+) (\d+)", m[9]) if a in W})); continue
        if pend:
            for x, h in A:
                k = x.match(l)
                if k: flush(h + k[1]); break
    flush("不明")
print("| 入り口 | 呼び出し | 出た問題 | 秒の合計 | 固定の割合 (時間の重み) | 全体比の平均 | 手間 (秒の換算) | うち node |\n|---|---|---|---|---|---|---|---|")
for k in sorted(n, key=lambda k: -share[k]):
    print(f"| {k} | {n[k]} | {len(prob[k])} | {sec[k]:.1f} | {fx[k]/max(sec[k],1e-9):.2f} | {share[k]/Q:.4f} | {tick[k]:.1f} | {node[k]/max(tick[k],1e-9):.2f} |")
print(f"\n({Q} 問、呼び出し {sum(n.values())} 本)")
