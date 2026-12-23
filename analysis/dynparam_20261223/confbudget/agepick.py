"""AGEDIAG の数え (logs/agediag*_*.log.gz の `MIP: AGEDIAG` の行) から、年齢の上限の規則が選ぶ年齢を見積もる (数えだけ、試作の前)。
  python3 agepick.py [腕 (既定 agediag)] → 問題・種ごとの表
区切り b の年齢は 0, 1, 2〜3, …, 512〜1023, 1024〜。区切りごとに 調べた回数 n_b・見た文字 l_b・矛盾 u_b・締め f_b。
- 規則 N (HEAD5 の案): 年齢 a 以降の「使われ方 ÷ 手間」R(a) = Σ_{b≥a} (u_b+f_b) / Σ_{b≥a} l_b が、新しい節の一生の R(0) を下回る最初の区切りで捨てる。
- 規則 V: 1 回の使われで浮く手間を「ノード 1 つ分」とみて、その手間を見た文字の数に換える (V = (全体の秒 − 池の伝播の秒) / ノード数 ÷
  (池の伝播の秒 / 見た文字の数))。区切り b の 1 回の調べの得 h_b × V (h_b = 使われた回数 / n_b) が手間 l_b / n_b を下回る最初の区切りで捨てる。
  V_p は矛盾だけを数える形、V_a は締めも同じ値で数える形 (締めの得はノード 1 つ分より小さいので、V_a は延ばす側の見積もり)。
「捨てる区切り」は、その区切りの下端の年齢 (例 区切り 5 なら 16) を上限にする意味。数えのない区切りから先は見込みが立たないので、今の 1000 のまま。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
ARM = sys.argv[1] if len(sys.argv) > 1 else "agediag"
LOW = [0, 1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024]
def pick_first(cond, nb):
    for b in range(nb):
        if cond(b): return LOW[b]
    return 1000
rows = [json.loads(l) for l in open(D / "res_agediag.jsonl")]
print("| 問題 | 種 | 状態 秒 ノード | 池の伝播の秒 | 長さの区切り | 見た文字 (全体の割合) | 使われ (矛盾/締め) | V (文字) | 規則 N | 規則 V_p | 規則 V_a | 年齢の区切りごとの h_b (使われ/調べ) |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
for r in rows:
    if r["arm"] != ARM: continue
    f = D / "logs" / f"{r['arm']}_{r['problem']}_s{r['seed']}_t{r['threads']}.log.gz"
    txt = gzip.open(f, "rt").read()
    cls = {}
    for m in re.finditer(r"MIP: AGEDIAG len class (\d+): (.*)", txt):
        t_ = [[0] * 4 for _ in LOW]
        for b, cell in enumerate(m.group(2).split()):
            for k, x in enumerate(cell.split("/")): t_[b][k] += int(x)
        cls[int(m.group(1))] = t_
    pool = re.search(r"clause pool propagation ([0-9.]+)s", txt)
    pool_s = float(pool[1]) if pool else 0.0
    res = r["result"]; t = res.get("time") or 300.0; nodes = max(1, res.get("nodes") or 1)
    Lall = sum(x[1] for t_ in cls.values() for x in t_)
    if Lall == 0 or pool_s == 0: continue
    V = ((t - pool_s) / nodes) / (pool_s / Lall)
    for k in sorted(cls):
        tot = cls[k]
        L = sum(x[1] for x in tot); U = sum(x[2] for x in tot); F = sum(x[3] for x in tot)
        if L < 0.01 * Lall: continue
        nb = max((b for b in range(len(LOW)) if tot[b][0] > 0), default=0) + 1
        R = lambda a: sum(x[2] + x[3] for x in tot[a:nb]) / max(1, sum(x[1] for x in tot[a:nb]))
        r0 = R(0)
        pN = pick_first(lambda b: b > 0 and R(b) < r0, nb)
        pVp = pick_first(lambda b: tot[b][0] > 0 and tot[b][2] / tot[b][0] * V < tot[b][1] / tot[b][0], nb)
        pVa = pick_first(lambda b: tot[b][0] > 0 and (tot[b][2] + tot[b][3]) / tot[b][0] * V < tot[b][1] / tot[b][0], nb)
        hb = " ".join(f"{(x[2]+x[3])/x[0]:.0e}" if x[0] else "-" for x in tot[:nb])
        lab = {0: "1", 1: "2", 2: "3-4", 3: "5-8", 4: "9-16", 5: "17-32", 6: "33-64", 7: "65-128"}.get(k, f"c{k}")
        print(f"| {r['problem']} | {r['seed']} | {res.get('status')} {t:.1f} {nodes} | {pool_s:.1f} | {lab} | {L:.2e} ({100*L/Lall:.0f}%) | {U}/{F} | {V:.0f} | {pN} | {pVp} | {pVa} | {hb} |")
