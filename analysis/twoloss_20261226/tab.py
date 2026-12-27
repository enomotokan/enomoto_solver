"""当方の木の腕の表 (res.jsonl と logs/)。python3 tab.py"""
import gzip, json, re, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
OPT = {"tr": 130596, "un": 19635558.244}
print("| 問題 | 種 | 腕 | 終わり | 秒 | ノード | 根の下界の残り | 終わりの残り | 分離の回 (加えた) | 候補 0 | 分離の秒 | LP の行 | 反復/LP | LP の秒 | 強分枝の秒 |\n|" + "---|" * 15)
R = [json.loads(l) for l in open("res.jsonl")]
for r in sorted(R, key=lambda r: (r["problem"][:2], r["seed"], r["tag"])):
    x = r["result"]; o = OPT[r["problem"][:2]]; T = gzip.open(f"logs/{r['tag']}_{r['problem']}_t1_s{r['seed']}.log.gz", "rt", errors="replace").read()
    g = lambda p: (re.findall(p, T) or [("?",) * 9])[-1]
    d = g(r"node diag: nodes (\d+) node LPs (\d+) mean rows ([\d.]+) iters (\d+) \(([\d.]+)/LP\) LP secs ([\d.]+) sep rounds (\d+) added (\d+) node cut secs ([\d.]+)")
    n0 = g(r"no candidates (\d+)()"); sb = g(r"sb_secs ([\d.]+)()"); b = x.get("bound"); rb = x.get("root_bound")
    print(f"| {r['problem']} | {r['seed']} | {r['tag']} | {x['status']} | {x['time']:.0f} | {x['nodes']} | {'' if rb is None else format(o - rb, '.0f')} | {'' if b is None else format(max(0, o - b), '.0f')} | {d[6]} ({d[7]}) | {n0[0]} | {d[8]} | {d[2]} | {d[4]} | {d[5]} | {sb[0]} |")
