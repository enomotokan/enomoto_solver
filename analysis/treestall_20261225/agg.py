"""木の計測の集計: python3 agg.py <結果の jsonl> <生のログの dir>
当方は LBNODE をスレッドと再始動で合計する。LP ms/回・反復/LP は番号 0 のスレッドの最後の再始動の後だけ (node diag の行)。ノード/秒 は最初の木の始まりから。min% = 処理したノードのうち大域の下界最小だった割合、列% = 待ち行列 (下界最小・推定値) から取った割合、
上% = LP の値が取り出したときの下界より上がった割合 (ENODE の lp > plb)。HiGHS は HTS の行 (HiGHS の上% は強分枝で先に上がった分を含まず少なめ)。"""
import sys, json, gzip, re, os
KINDS = ["plunge", "sibling", "queue-min", "queue-est", "pool"]
NUM = r"([-+0-9.eE]+|-?inf|nan)"
print("| 問題 | 種 | 腕 | 根の下界 | 終わりの下界 | 解 | ノード | ノード処理の秒 (全スレッド。HiGHS はノード LP の秒) | LP ms/回 (番号 0) | 反復/LP | ノード/秒 | min% | 列% | 上% | 内訳 (潜り/兄弟/列min/列est/共有) |\n|---|--:|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|---|")
for l in open(sys.argv[1]):
    r = json.loads(l); q = r["result"]
    f = os.path.join(sys.argv[2], f"{r['tag']}_{r['problem']}_{r['solver']}{'' if r['seed'] == 1 else '_s%d' % r['seed']}.log.gz")
    cnt = {k: [0, 0, 0.0] for k in KINDS}; up = tot = 0; hts = None; nd = None; ts = None
    if os.path.exists(f):
        for s in gzip.open(f, "rt", errors="replace"):
            if s.startswith("LBNODE"):
                for k in KINDS:
                    m = re.search(rf"\b{k} (\d+)/(\d+)/([\d.]+)", s)
                    if m:
                        for i in range(3): cnt[k][i] += float(m[i + 1])
            elif "ENODE" in s:
                a, b = re.search(rf"\blp= ?{NUM}", s), re.search(rf"\bplb= ?{NUM}", s)
                if a and b:
                    a, b = float(a[1]), float(b[1])
                    if abs(a) < 1e300 and abs(b) < 1e300:
                        tot += 1; up += a > b + 1e-6 * max(1, abs(b))
            elif "node diag:" in s:
                m = re.search(r"node LPs (\d+) .*?\(([\d.]+)/LP\) LP secs ([\d.]+)", s)
                if m and float(m[1]): nd = (1000 * float(m[3]) / float(m[1]), m[2])
            elif "tree start outer" in s and ts is None:
                ts = float(re.search(r"outer ([\d.]+)", s)[1])
            elif "HTS end" in s:
                t = s.split("HTS end")[1].split(); hts = {t[i]: float(t[i + 1]) for i in range(0, len(t) - 1, 2)}
    pc = lambda a, b: f"{100 * a / b:.1f}" if b else "-"
    g = lambda x: "-" if x is None else f"{x:.8g}"
    if hts:
        n, am, lp, qn, u, br = hts["new"], hts["at_min"], hts["lp_s"], hts["pop"], pc(hts["up"], hts["lpopt"]), f"列から {hts['pop']:.0f} (うち最小 {hts['popmin']:.0f})"
    else:
        n = sum(c[0] for c in cnt.values()); am = sum(c[1] for c in cnt.values()); lp = sum(c[2] for c in cnt.values())
        qn = cnt["queue-min"][0] + cnt["queue-est"][0]; u = pc(up, tot); br = "/".join(f"{cnt[k][0]:.0f}" for k in KINDS)
    print(f"| {r['problem']} | {r['seed']} | {r['solver'] if r['solver'] == 'highs' else r['tag']} | {g(q.get('root_bound'))} | {g(q.get('bound'))} | {g(q.get('objective'))} | {q.get('nodes')} | {lp:.0f} | {f'{nd[0]:.1f}' if nd else (f'{1000 * lp / hts["eval"]:.1f}' if hts and hts['eval'] else '-')} | {nd[1] if nd else '-'} | {f'{n / (q["time"] - ts):.1f}' if ts and q.get('time', 0) > ts + 1 else '-'} | {pc(am, n)} | {pc(qn, n)} | {u} | {br} |")
