"""LCGEFFDIAG の行を走ごと・問題ごとに足し合わせて表にする。使い方: python3 agg.py [札]"""
import gzip, json, os, re, sys
from collections import defaultdict
D = os.path.dirname(os.path.abspath(__file__))
only = sys.argv[1] if len(sys.argv) > 1 else None

def add(a, b):
    if isinstance(b, list):
        return [add(x, y) for x, y in zip(a, b)] if a else list(b)
    return (a or 0) + b

runs = []
for l in open(f"{D}/res_eff.jsonl"):
    r = json.loads(l)
    if only and r["tag"] != only:
        continue
    f = f"{D}/logs/{r['tag']}_{r['problem']}_s{r['seed']}_t4_ours.log.gz"
    acc, n = {}, 0
    for x in gzip.open(f, "rt", errors="replace"):
        m = re.search(r"LCGEFFDIAG: (\{.*\})", x)
        if m:
            n += 1
            for k, v in json.loads(m[1]).items():
                acc[k] = add(acc.get(k), v)
    runs.append((r, n, acc))

for tag in ("effx", "eff"):
    sel = [q for q in runs if q[0]["tag"] == tag]
    if not sel:
        continue
    print(f"\n=== {tag}: {len(sel)} 本、行なし {[(q[0]['problem'], q[0]['seed']) for q in sel if not q[1]]}")
    print("LCG 秒/木秒 = 役の秒、替 = 木へ/LCG へ、訳 = 効率/打切値/待ち、成果 L = LCG 役中/木役中、T = 同")
    tot = {}
    for r, n, a in sel:
        if not n:
            continue
        tot = {k: add(tot.get(k), v) for k, v in a.items()} | {}
        if a["flips"][0] or sum(a["seg_dis"]) or sum(a["nd_dis"]):
            res = r["result"]
            print(f"{r['problem'][:22]:22} s{r['seed']} {res['status'][:8]:8} {res['time']:6.1f} LCG/木 {a['wall'][0]:6.1f}/{a['wall'][1]:6.1f}"
                  f" 替 {a['flips'][0]}/{a['flips'][1]} 訳 {'/'.join(map(str, a['why']))} L {a['p_l'][0]:.3g}/{a['p_l'][1]:.3g} T {a['p_t'][0]:.3g}/{a['p_t'][1]:.3g}"
                  f" seg {a['seg']} 違 {a['seg_dis'][1:]} nd {a['nd']} 違 {a['nd_dis'][1:]} 戻 {a['ret_dis'][1:]}"
                  f" wL {[round(x, 1) for x in a['w_lcg_dis']]} wT {[round(x, 1) for x in a['w_tree_dis']]}")
    print("合計", json.dumps({k: ([round(x, 2) for x in v] if isinstance(v, list) else round(v, 2)) for k, v in tot.items()}))
    act = [q for q in sel if q[1]]
    print("役が入れ替わった走", sum(1 for q in act if q[2]["flips"][0]), "/", len(act), " LCG の秒が 1 秒以上", sum(1 for q in act if q[2]["wall"][0] >= 1))

print("\n=== 問題ごと: 影の形で余分に「LCG の役にいるが木がよい」秒 (今の形の値を引いたもの)、1 秒以上か判断の違いが多い順")
print("取り分 = 形 4 の余分の秒をそのまま木へ回したときの、木の秒 (スレッドの数を掛けたもの) の増えの割合 (上限の目安)")
agg = defaultdict(dict)
for r, n, a in runs:
    if n:
        k = (r["tag"], r["problem"])
        agg[k] = {x: add(agg[k].get(x), v) for x, v in a.items()} | {"runs": agg[k].get("runs", 0) + 1, "time": agg[k].get("time", 0) + r["result"]["time"]}
def ex(a, k): return a["w_lcg_dis"][k] - a["w_lcg_dis"][0]
for k, a in sorted(agg.items(), key=lambda q: -max(ex(q[1], i) for i in range(1, 5))):
    if max(ex(a, i) for i in range(1, 5)) >= 0.5 or a["why"][0]:
        print(f"{k[0]:4} {k[1]:20} 走 {a['runs']} 計 {a['time']:.1f} 秒 LCG 役 {a['wall'][0]:.1f} 効率で戻し {a['why'][0]} うち違 {a['ret_dis'][1:]} 余分 {[round(ex(a, i), 1) for i in range(1, 5)]}"
              f" 取り分 {100 * ex(a, 4) / a['t_tree']:.1f}%  形 4 の効率 LCG {(a['p_lcg'] - a['p_l'][1]) / a['t_lcg'] if a['t_lcg'] else 0:.3g} 木 {(a['p_t'][1] + a['p_l'][1]) / a['t_t'][1] if a['t_t'][1] else 0:.3g}"
              f" 今の効率 LCG {a['p_lcg'] / a['t_lcg'] if a['t_lcg'] else 0:.3g} 木 {a['p_tree'] / a['t_tree'] if a['t_tree'] else 0:.3g}")
print("\n=== LCG の役が 1 秒以上で、木の役に一度も移らなかった走")
for r, n, a in runs:
    if n and a["wall"][0] >= 1 and not a["flips"][0]:
        print(r["tag"], r["problem"], r["seed"], f"LCG の役 {a['wall'][0]:.1f} 秒 p_lcg {a['p_lcg']:.3g} p_tree {a['p_tree']:.3g} seg {a['seg']} {r['result']['status']} {r['result']['time']:.1f}")
print("\n=== 形 4 で、木の役に入ってから最初に戻す分 (木の役の秒の食い違い、0.5 秒以上)")
for k, a in agg.items():
    if a["w_tree_dis"][4] - a["w_tree_dis"][0] >= 0.5:
        print(k, round(a["w_tree_dis"][4], 1), "秒、判断", a["nd_dis"][4], "回、走", a["runs"])
for tag in ("effx", "eff"):
    s = [a for k, a in agg.items() if k[0] == tag]
    print(tag, "余分の計", [round(sum(ex(a, i) for a in s), 1) for i in range(1, 5)], "役の秒の計", round(sum(sum(a["wall"]) for a in s), 1), "走の秒の計", round(sum(a["time"] for a in s), 1))
