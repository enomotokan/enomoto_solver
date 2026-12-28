"""解がまだない間に回した局所探索のうち、前の回が失敗した後の回 (= 飛ばす候補) の秒と、そこから初めて解が出た割合 (HEAD5 の依頼 2026-12-28)。
既にあるログ (名前に def の付くもの) を読むだけ。analysis/ から: python3 infeas2_20261228/skipcount.py > infeas2_20261228/skipcount.txt
種類: 甲 = FJ + Local-MIP (前処理の前の PRECHAIN L、Feasibility Pump の第 3 段、robust FJ)、乙 = 局所探索 (local search)。
違反の最小は 1T の甲ではログに出ないので、「前の回が解なしで終わった」を条件にする。「違反を更新しなかった」回はこの中に含まれるので、(a) の秒は上限。"""
import collections, glob, gzip, json, os, re, statistics as st
FAM = [('L', re.compile(r'PRECHAIN L: 1-thread FJ \+ Local-MIP before.*? round ([\d.]+)s \(cap [^)]*\): (no solution|solution)')),
       ('FP3', re.compile(r'FP stage 3 LS: cap [\d.]+s, ([\d.]+)s .*accepted (true|false)')),
       ('rFJ', re.compile(r'early FJ/Local-MIP for the feasibility problem: .*found (true|false) by .*?\(([\d.]+)s'))]
LS = re.compile(r'^MIP: root heuristic local search: (.*) \(([\d.]+)s\)')
INC = re.compile(r'^MIP: (new incumbent|start solution from before the restart: accepted true)|PRECHAIN[^:]*: .*(solution [-\d]|best solution (known|found))|incumbent Some|first at \d')
dirs = ['removeC_20261224/logs', 'infeas_20261224/logs_ab', 'infeas_20261224/logs', 'polishroot_20261224/logs', 'boundgap_20261224/logs', 'rootwaste_20261226/logs', 'diveint_20261226/logs']
R = {}
for d in dirs:
    for f in sorted(glob.glob(d + '/*')):
        b = os.path.basename(f)
        if 'def' not in b or 'highs' in b: continue
        try: L = (gzip.open(f, 'rt', errors='replace') if f.endswith('gz') else open(f, errors='replace')).read().splitlines()
        except (OSError, EOFError): continue
        inc = False; ev = []
        fin = [m for l in L[-400:] for m in [re.search(r'finish start (\w+) \(([\d.]+)s\)', l)] if m]
        out = re.search(r'TRSTAT: tree start outer ([\d.]+) solve ([\d.]+)', '\n'.join(L))
        # 求解全体の秒 = 終わりの秒 + 前処理の秒 (木に入らずに終わったものは前処理の秒が分からないので 0)
        end = (fin[-1][1], float(fin[-1][2]) + (float(out[1]) - float(out[2]) if out else 0)) if fin else None
        for l in L:
            if INC.search(l) and 'incumbent None' not in l and 'no solution' not in l: inc = True
            for k, r in FAM:
                m = r.search(l)
                if m:
                    s, ok = (float(m[2]), m[1] == 'true') if k == 'rFJ' else (float(m[1]), m[2] in ('solution', 'true'))
                    if not inc and s >= 0.05: ev.append((k, s, ok))  # 0.05 秒未満はサブ MIP の中の回 (外側の繰り返しではない)
                    if ok: inc = True
            m = LS.search(l)
            if m and not inc and 'skipped' not in m[1]: ev.append(('LS', float(m[2]), m[1] != 'none')); inc |= m[1] != 'none'
            if l.startswith('TRSTAT: tree start'): break
        R[d + '/' + b] = (ev, end)
json.dump(R, open('/tmp/claude-0/s/175376394207/scratchpad/skip_ev.json', 'w'))
names = [os.path.basename(p)[:-4] for p in glob.glob('../.miplib_cache/*.mps')]
names.sort(key=len, reverse=True)
P = collections.defaultdict(list); un = 0
for f, (ev, end) in R.items():
    b = os.path.basename(f); p = next((n for n in names if n in b), None)
    if p is None: un += 1; continue
    P[p].append((ev, end))
tot = sum(map(len, P.values())); print(f'ログ {len(R)} 本 (問題名の分からない {un} 本を除く)、問題 {len(P)}')
T = collections.Counter(); rows = []
for p, E in P.items():
    a = []; hit = nrep = 0; sh = []; stt = collections.Counter()
    for ev, end in E:
        seen = 0; s = 0
        for k, sec, ok in ev:
            if k == 'LS': T['LS', ok] += 1; continue
            if seen: s += sec; nrep += 1; hit += ok; T['rep ' + k, ok] += 1
            else: T['first ' + k, ok] += 1
            seen = 1
        a.append(s); stt[end[0] if end else '?'] += 1
        if end and end[0] in ('Optimal', 'Infeasible') and s: sh.append(s / max(end[1], s))
    if nrep: rows.append((st.mean(a), p, len(E), nrep, hit, st.mean(sh) if sh else None, dict(stt)))
print('回の数 (種類, 解が出たか):', *(f'{k[0]}:{"出た" if k[1] else "出ない"} {v}' for k, v in sorted(T.items())), sep='\n  ')
print('\n| 問題 | ログ | 繰り返しの秒 (1 本の平均) | 繰り返しの回 | そこで初めて解 | 解き終わった走の秒に占める割合 | 終わり方 |\n|---|---|---|---|---|---|---|')
for a, p, n, r, h, q, t in sorted(rows, key=lambda x: -x[0]): print(f'| {p} | {n} | {a:.2f} | {r} | {h} | {"-" if q is None else f"{q:.0%}"} | {t} |')
