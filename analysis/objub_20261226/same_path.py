"""1T の 2 つの腕のログの道筋を比べて 1 問 1 行にまとめる: same_path.py 場所 腕1 腕2
解けた問題は終わりの数 (ノード・LP の反復・下界) まで、時間切れは時計の後の集計を除き、暫定解の列 (値とノード) の短いほうの長さまでを比べる"""
import glob, json, os, re, sys
d, a, b = sys.argv[1:4]
def rd(p):
    t = open(p, errors='replace').read(); inc = re.findall(r'^MIP: new incumbent (\S+) at node (\d+)', t, re.M)
    r = re.findall(r'^\{"sense.*', t, re.M); r = json.loads(r[-1]) if r else {}
    it = [m for l in t.split('\n') if 'sub-MIP' not in l for m in re.findall(r'TICKS cpu .* total .* lpit (\d+)', l)]
    return t, inc, r, it[-1:] 
K = ('status', 'objective', 'best_bound', 'nodes', 'root_bound', 'root_lp_value'); n = {}; out = []
for f in sorted(glob.glob(f'{d}/*.{a}.log')):
    nm = os.path.basename(f)[:-len(a) - 5]; g = f'{d}/{nm}.{b}.log'
    if not (os.path.exists(g + '.ok') and os.path.exists(f + '.ok')): continue
    (ta, ia, ra, la), (tb, ib, rb, lb) = rd(f), rd(g)
    again = 'presolving again' in tb; objub = 'MIP: OBJUB' in tb; m = min(len(ia), len(ib))
    if ra.get('status') == rb.get('status') != 'time_limit' and ra: k = '解けた・全部一致' if all(ra.get(x) == rb.get(x) for x in K) and la == lb and ia == ib else '解けた・違う'
    elif ra and rb and ia[:m] == ib[:m] and all(ra.get(x) == rb.get(x) for x in K[4:]): k = '時間切れ・途中まで一致'
    else: k = '違う'
    n[k, objub] = n.get((k, objub), 0) + 1; out.append((k, nm, objub, again, f'解 {len(ia)}/{len(ib)} ノード {ra.get("nodes")}/{rb.get("nodes")} 下界 {ra.get("best_bound")}/{rb.get("best_bound")} {ra.get("status")}/{rb.get("status")} 秒 {ra.get("time",0):.1f}/{rb.get("time",0):.1f}'))
for x in sorted(out, key=str): print(*x)
print('まとめ (種類, OBJUB の行があるか): 数', n)
