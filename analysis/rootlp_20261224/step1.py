"""既存の行から、当方の根の LP に 60 秒以上かかるか、終わらなかった問題を拾う (READMEの 1 節)。
終わらない = root_lp_time が無く、時間切れで、ノードが 0 か無い (前処理で解けた・打ち切りとは区別できないので理由は log で確かめる)。"""
import glob, json, collections
SRC = {'rel240f': '../rel240f_20261223/res_s*.jsonl', 'rel240d': '../rel240d_20261209/res_*.jsonl',
       'coll': '../v031cmp_20261223/res_coll_*.jsonl', 'coll_old': '../v031cmp_20261221/res_coll_*.jsonl', 'gap': '../boundgap_20261224/res_m.jsonl'}
hi = collections.defaultdict(dict); rows = []; seen = collections.Counter(); cfgs = collections.defaultdict(collections.Counter)
for s, g in SRC.items():
    for f in sorted(glob.glob(g)):
        for l in open(f):
            try: d = json.loads(l)
            except ValueError: continue
            r = d.get('result') or {}; c = d.get('cfg') or d.get('solver') or d.get('arm') or '?'; p = d.get('problem')
            cfgs[s][c] += 1
            if 'highs' in c or 'scip' in c:
                hi[p][s + ':' + c] = (r.get('time'), r.get('bound'), r.get('nodes')); continue
            if 'root_lp_time' not in r: continue
            seen[s] += 1; t = r['root_lp_time']
            bad = t is None and r.get('status') == 'time_limit' and not r.get('nodes')
            if bad or (t is not None and t >= 60):
                rows.append(dict(p=p, src=s, cfg=c, seed=d.get('seed'), tl=d.get('tl'), t=t, bound=r.get('bound'), tot=r.get('time')))
if __name__ == '__main__':
    print(dict(seen)); print({k: dict(v) for k, v in cfgs.items()})
    by = collections.defaultdict(list)
    for r in rows: by[r['p']].append(r)
    json.dump({p: v for p, v in sorted(by.items())}, open('step1.json', 'w'), indent=0)
    for p, v in sorted(by.items()):
        print(p, '|', ' '.join(f"{r['src']}/{r['cfg']}/{r['tl']}:{'終わらず' if r['t'] is None else round(r['t'])}({r['bound'] if r['bound'] is None else format(r['bound'],'.6g')})" for r in v),
              '| ', ' '.join(f"{k}:{x[0] and round(x[0])}s b={x[1] if x[1] is None else format(x[1],'.6g')} n={x[2]}" for k, x in hi[p].items()))
