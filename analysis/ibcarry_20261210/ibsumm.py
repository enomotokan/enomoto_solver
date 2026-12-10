"""IBCARRY の集計: python3 ibsumm.py res2_4t.jsonl ... 問題ごとに再スタートの子ごとの (作り直した本数, 親の物で子でも意味のある数, そのうち子に無い数)"""
import json, re, sys
for f in sys.argv[1:]:
    print('==', f)
    T = [0, 0, 0, 0]
    for l in open(f):
        r = json.loads(l)
        ks = [k for k in r['keep'] if 'IBCOUNT' in k]
        out = []
        cur = None
        for k in ks:
            m = re.search(r'restarts (\d+) cols (\d+) implied bounds (\d+)', k)
            if m: cur = (int(m.group(1)), int(m.group(3))); continue
            m = re.search(r'previous tree problem: (\d+) implied bounds; on non-binary columns still meaningful here (\d+), of which missing here (\d+); on binary columns (\d+), of which missing here \(also not a conflict edge\) (\d+)', k)
            if m and cur and cur[0] > 0:
                p, live, miss, l01, m01 = map(int, m.groups())
                out.append(f"r{cur[0]}: 親 {p} → 子 {cur[1]}、0-1 でない列: 意味あり {live} 子に無い {miss}、0-1 列: 意味あり {l01} 子に無い (組にも無い) {m01}")
                T[0] += live; T[1] += miss; T[2] += l01; T[3] += m01
        if out: print(f"  {r['problem']}: " + ' | '.join(out))
    print(f"  計: 0-1 でない列 意味あり {T[0]} 子に無い {T[1]} ({100*T[1]/max(1,T[0]):.1f}%)、0-1 列 意味あり {T[2]} 子に無い (組にも無い) {T[3]} ({100*T[3]/max(1,T[2]):.1f}%)")
