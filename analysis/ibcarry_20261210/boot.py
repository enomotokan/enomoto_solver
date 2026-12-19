"""IBCARRY の比の 95% 区間 (問題単位のブートストラップ、10000 回、乱数の種 0): python3 boot.py cmp_4t.jsonl cmp_1t.jsonl
比は ibc/def の (時間 + 1) の幾何平均。時間切れは TL で数える。各問題の種 1〜3 の対をまとめて引く"""
import json, math, random, re, sys
for f in sys.argv[1:]:
    R = {}; add = set()
    for l in open(f):
        r = json.loads(l); R[(r['problem'], r['seed'], r['tag'])] = r
        if any(re.search(r'IBCARRY: restart \d+: [1-9]\d* implied', k) for k in r['keep']): add.add((r['problem'], r['seed']))
    ok = lambda r: r['result']['status'] in ('optimal', 'infeasible')
    t = lambda r: r['result']['time'] if ok(r) else r['tl']
    def run(name, sel):
        by = {}
        for (p, s) in sel:
            by.setdefault(p, []).append(math.log((t(R[(p, s, 'ibc')]) + 1) / (t(R[(p, s, 'def')]) + 1)))
        ps = sorted(by); rng = random.Random(0); est = []
        for _ in range(10000):
            xs = [x for p in (rng.choice(ps) for _ in ps) for x in by[p]]
            est.append(math.exp(sum(xs) / len(xs)))
        est.sort(); allx = [x for p in ps for x in by[p]]
        print(f"  {name}: 比 {math.exp(sum(allx)/len(allx)):.3f}  95% 区間 [{est[249]:.3f}, {est[9749]:.3f}]  ({len(allx)} 回、{len(ps)} 問)")
    keys = sorted({(p, s) for p, s, _ in R})
    print('==', f)
    run('両方解けた回', [k for k in keys if ok(R[k + ('def',)]) and ok(R[k + ('ibc',)])])
    run('全部の回 (時間切れは TL)', keys)
    run('足した回', [k for k in keys if k in add])
