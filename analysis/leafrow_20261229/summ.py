"""LEAFROW の集計。使い方: python3 analysis/leafrow_20261229/summ.py [res.jsonl] [スレッド] [腕]  → 表 (Markdown)
1 走の中の全部の探索役 (LCG のスレッド・木の取り分・前処理) の行を足す。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
F = D / (sys.argv[1] if len(sys.argv) > 1 else "res.jsonl")
TH = int(sys.argv[2]) if len(sys.argv) > 2 else 4
ARM = sys.argv[3] if len(sys.argv) > 3 else "tree"


def add(a, b):
    if a is None:
        return b
    if isinstance(b, list):
        return [add(x, y) for x, y in zip(a, b)]
    if isinstance(b, (int, float)):
        return a + b
    return b


def tot(rows, kind):
    o = {}
    for r in rows:
        if r["kind"] == kind:
            for k, v in r.items():
                o[k] = max(o.get(k, 0), v) if k in ("max_rows", "max_nnz", "ints_max", "cl_max") else add(o.get(k), v)
    return o


pc = lambda a, b: f"{100 * a / b:.0f}%" if b else "—"  # noqa: E731
T1, T2, T3, ok, n = [], [], [], [], 0
rtn = []
for l in F.read_text().splitlines():
    r = json.loads(l)
    p, th, tl, seed, arm = r["key"]
    if th != TH or arm != ARM:
        continue
    a, t = tot(r["leafrow"], "leaf"), tot(r["leafrow"], "tree")
    if not a:
        T1.append((0, f"| {p} | 0 |"))
        continue
    made = sum(a["made"])
    sc, scr = sum(map(sum, a["sc"])), a["sc"][0][1] + a["sc"][1][1]
    st, stw = sum(map(sum, a["st"])), a["st"][0][1] + a["st"][1][1]
    base = a["conf_leafcl"] + a["lin_leaf"][1]
    net = a["dead"][1] - sc
    # LCG の秒: 影の仕事 (葉・木の調べと連鎖) を除いた残り
    run = a["run_secs"] - a["secs"] - a["cas_secs"] - t.get("secs", 0) - t.get("cas_secs", 0)
    A, B, C = sc >= 0.1 * base and sc > 0, net >= 0.05 * a["conf"], a["secs"] <= 0.1 * run
    cnt = made >= 20
    n += cnt
    if cnt and A and B and C:
        ok.append(p)
    if cnt and sc + st and scr + stw >= 0.1 * (sc + st):
        rtn.append(p)
    T1.append((made, f"| {p} | {a['leaves']} | {a['made'][0]} / {a['made'][1]} | {pc(sum(a['learned']), made)} | {a['ints'] / made:.0f} ({a['ints_max']}) | {a['cl_len'] / a['cl']:.0f} | {pc(a['cont_rows'], made)} | {pc(a['cont_inf'], made)} | {pc(a['proj_ok'], a['cont_rows'])} | {a['max_rows']} / {a['max_nnz'] / 1e3:.0f}k |" if made and a["cl"] else f"| {p} | {a['leaves']} | {a['made'][0]} / {a['made'][1]} |"))
    T2.append((made, f"| {p} | {a['conf']} | {a['conf_leafcl']} / {a['lin_leaf'][1]} | {sc} ({scr}) | {pc(sc, base)} | {a['dead'][1]} | {pc(net, a['conf'])} | {pc(a['dead'][2], a['leaves'])} | {st} ({stw}) | {a['cas'][1]} / {a['cas'][0]} | {a['retarget']} | {pc(a['secs'], run)} | {run:.1f} / {r['res'].get('time') or tl:.0f} | {''.join(x for x, y in zip('ABC', (A, B, C)) if y) or '—'}{'' if cnt else ' (少)'} | {a['bad_sol'] + t.get('bad_sol', 0)} |"))
    if t:
        ts, tst, w = sum(map(sum, t["sc"])), sum(map(sum, t["st"])), lambda x, y: f"{x / y:.3f}" if y else "—"
        T3.append((made, f"| {p} | {a['rows']} | {a['kept']} | {a['ever']} | {pc(a['keep_sc'], sc)} | {pc(a['keep_st'], st)} | {pc(a['keep_terms'], a['check_terms'])} | {w(sc, a['rows'])} / {w(st, a['rows'])} | {t['rows']} | {t['ever']} | {ts} / {tst} | {w(ts, t['rows'])} / {w(tst, t['rows'])} | {pc(t['dead'][1] - ts, a['conf'])} | {pc(t['secs'], run)} |"))
for h, T in (("| 問題 | 葉の LP | 不等式 目的 / Farkas | c-MIR で今も残る | 整数列 平均 (最大) | 節の長さ | 連続列が残る | 右辺に移せない | 移しても破れ | 溜めの最大 行 / 項 |", T1),
             ("| 問題 | 衝突 | 葉の節 / 葉の c-MIR の行の矛盾 | 影の矛盾 (締め直し) | 比 | その下の衝突 | 避けられる衝突 | 避けられる葉の LP | 影の締め (締め直し) | 連鎖の矛盾 / 試し | 締め直し | 手間 | LCG の秒 / 求解の秒 | 線 | 見張り |", T2),
             ("| 問題 | 葉の行 | 選で残る | 一度でも出した | 選の矛盾 | 選の締め | 選の手間 | 葉 1 本の矛盾 / 締め | 木の行 | 出した木の行 | 木の矛盾 / 締め | 木 1 本の矛盾 / 締め | 木で避けられる衝突 | 木の手間 |", T3)):
    print(h)
    print("|" + "---|" * (h.count("|") - 1))
    for _, x in sorted(T, key=lambda e: -e[0]):
        print(x)
    print()
print(f"数えた問題 {n}、見込みあり {len(ok)}: {ok}")
print(f"締め直しの分が 1 割以上: {len(rtn)}: {rtn}")
