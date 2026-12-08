"""補足の計測 (res2.jsonl、4T・def・種 1、診断 LCGPROOF + LCGWASTE) の集計 → 標準出力 (Markdown)。
- t* は本計測と同じ (summ.py の topt)。LCGPROOF の行を t* で分け、後の差を出す。
- 1 (専用スレッドの中身、t* の後): LCG の秒・木の役で待った秒、矛盾、決定、矛盾したときの決定の深さの平均 (と通しの最大)、学んだ節の数と平均の長さ、
  目的と打ち切りの行の伝播の矛盾・締めた数、閉じた時刻、木が LCG の節で刈った数 (lcg_conf、0 番のスレッド)・締めた数 (lcg_tight)。
- 2 (詰まる理由の材料): 後の秒のうち LCG が回った割合 (lcgt_secs / (lcgt_secs + parked))、目的の行の矛盾 / 矛盾、1 秒あたりの矛盾、平均の深さ。
- 3 (LCGWASTE の after_inc): 最後に刈りの上限が締まった後に 0 番のスレッドが取り出したノードを、[打ち切り値で閉じた, 実行不能で閉じた, 分枝した]
  × [全部, 取り出したときに LCG の節で刈れた, 後で学んだ節で刈れる] で数える。
- 4: 開いたノード (0 番のスレッドの待ち行列 + 共有の待ち行列) の深さと、下界と刈りの上限の差 (|上限| と 1 の大きい方で割る) の 10/50/90 % 点を、
  t* の後の最後の tick の行 (終わりの行の直前) で出す。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
sys.argv = [sys.argv[0], str(D / "res_s0.jsonl")]  # summ.py の関数を使う (表は捨てる)
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    import summ as S  # noqa: E402
R2 = [json.loads(l) for l in open(D / "res2.jsonl") if l.strip()]


def rows(r):
    out = []
    for l in (r["result"].get("lcg") or {}).get("proof") or []:
        f = l.split(); tag = f[2]; f = f[3:]
        out.append((tag, {f[i]: f[i + 1] for i in range(0, len(f) - 1, 2)}))
    return out


def num(d, k):
    try: return float(d.get(k, 0))
    except ValueError: return float("nan")


print("# 補足の計測 (4T、既定、種 1、300 秒、診断 LCGPROOF + LCGWASTE)\n")
print("### 1・2. 最適解の後の LCG の専用スレッド (t* の後の差。「後の秒」は t* から終わりまで)\n")
print("| 問題 | 結果 T / t* | 後の秒 | LCG が回った秒 / 木の役で待った秒 | 矛盾 (1 秒あたり) | 目的の行の矛盾 / 締め | 決定 | 矛盾の深さ 平均 (最大) | 学んだ節 (平均の長さ) | 木で刈った / 締めた (LCG の節) | LCG が閉じた |")
print("|---|---|---:|---|---|---|---:|---|---|---|---|")
W = []
for r in sorted(R2, key=lambda r: r["problem"]):
    ts = S.topt(r); T = S.T(r); rs = rows(r)
    if not rs: print(f"| {r['problem']} | {S.st(r)} | - |"); continue
    to = ts if ts is not None else 0.0
    # 再スタートで数が戻ることがある: 専用スレッドの数は求解ごと。ここでは最後の求解の中で前後を取る (戻ったら前を 0 にする)
    a = None; prev = None
    for tag, d in rs:
        if prev is not None and num(d, "nodes") < num(prev, "nodes"): a = None
        if num(d, "t") <= to: a = d
        prev = d
    e = rs[-1][1]; a = a or {}
    dif = lambda k: num(e, k) - num(a, k)
    sec = dif("lcgt_secs"); park = dif("lcgt_parked"); conf = dif("lcgt_conf"); dn = dif("lcgt_dep_n")
    dep = dif("lcgt_dep_sum") / dn if dn > 0 else float("nan")
    lrn = dif("lcgt_learned"); ln = dif("lcgt_len_sum") / lrn if lrn > 0 else float("nan")
    closed = e.get("lcgt_closed_ms", "0")
    print(f"| {r['problem']} | {T:.0f}{'' if S.solved(r) else '未'} / {'-' if ts is None else f'{ts:.0f}'} | {T - to:.0f} | {sec:.1f} / {park:.1f} | {conf:.0f} ({conf / sec if sec > 0 else 0:.0f}) | {dif('lcgt_obj_conf'):.0f} / {dif('lcgt_obj_tight'):.0f} | {dif('lcgt_dec'):.0f} | {dep:.1f} ({e.get('lcgt_dep_max')}) | {lrn:.0f} ({ln:.1f}) | {dif('lcg_conf'):.0f} / {dif('lcg_tight'):.0f} | {'-' if closed in ('0', None) else f'{int(closed) / 1000:.1f} 秒'} |")
    W.append(r)
print()
print("### 3. 最後の暫定解の後に 0 番のスレッドが取り出したノード (LCGWASTE。[全部, 取り出したときに LCG の節で刈れた, 後で学んだ節で刈れる])\n")
print("| 問題 | 最後に上限が締まった秒 | 打ち切り値 (LP の下界) で閉じた | 実行不能で閉じた | 分枝した | 下界で閉じたうち LCG でも刈れた割合 | LCG で刈れたうち下界で閉じた割合 | 履歴の節 |")
print("|---|---:|---|---|---|---|---|---:|")
for r in W:
    ls = [l for l in (r["result"].get("lcg") or {}).get("lines") or [] if l.startswith("LCGWASTE: ")]
    if not ls: print(f"| {r['problem']} | - |"); continue
    try: j = json.loads(ls[-1][len("LCGWASTE: "):])
    except json.JSONDecodeError: print(f"| {r['problem']} | (行が切れた) |"); continue
    b, i, br = j["after_inc"]["bound"], j["after_inc"]["infeas"], j["after_inc"]["branched"]
    lc = b[1] + i[1] + br[1]
    print(f"| {r['problem']} | {j['t_inc']:.1f} | {b} | {i} | {br} | {b[1] / b[0] if b[0] else 0:.3f} | {b[1] / lc if lc else 0:.3f} ({lc}) | {j['hist']} |")
print()
print("### 4. 開いたノード (t* の後の最後の tick の行。0 番のスレッドの待ち行列 + 共有の待ち行列)\n")
print("| 問題 | 時刻 | 開いた数 | 深さ 10/50/90 % (最大) | 下界と上限の差 10/50/90 % (相対) |")
print("|---|---:|---:|---|---|")
for r in W:
    ts = [d for tag, d in rows(r) if tag == "tick" and d.get("open") not in (None, "0")]
    if not ts: print(f"| {r['problem']} | - | 0 | - | - |"); continue
    d = ts[-1]
    print(f"| {r['problem']} | {num(d, 't'):.0f} | {d['open']} | {d['dq10']}/{d['dq50']}/{d['dq90']} ({d['dmax']}) | {d['gq10']}/{d['gq50']}/{d['gq90']} |")
