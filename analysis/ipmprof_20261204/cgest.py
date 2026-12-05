"""共役勾配法 (CG) で初めの反復を解く案の見積もり。当方のログ (ENOMOTO_DEBUG_IPM の IPM prof2) と IPX の開発用ログ (log_dev_level=1 の kktiter) から。
使い方: python cgest.py res.jsonl [IPX の開発用ログの印 (例 ipx4_dev)]
- 分解 1 回の平均の秒 tf/nf (1 回目を除く)、代入 1 回の秒 tt/nt、K·x 1 回の秒 tk/nk (= CG 1 回の手間の目安: A D Aᵀ v の積と同じ程度)。
- 損得の分かれ目 N* = (分解 1 回 + 1 反復の代入) / K·x 1 回: 内点法の 1 反復の Newton 系を CG で N* 回以内で解ければ、直接法より安い。
- k 反復を CG にしたときに減る秒の上限 = k × (分解 1 回 + 1 反復の代入) − (CG の手間)。全部 CG にできた場合の上限も出す。
- 因子の大きさ: nnz(L) × 8 バイト (値だけ。索引と多前線の作業領域は別)。
- IPX の kktiter: 反復ごとの共役残差法の回数 (基底の前処理を作る前と後)。"""
import json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
rs = [json.loads(l) for l in open(sys.argv[1])]
dev = sys.argv[2] if len(sys.argv) > 2 else None
print("| 問題 | 系 | nnz(L) | L の値 (MB) | 反復 | 分解 1 回 (1 回目) | 1 反復の代入 | K·x 1 回 | 分かれ目 N* | 分解+代入の計 / 内点法の計 | IPX の kktiter (前処理の前 / 後、反復あたりの中央値) |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for r in rs:
    if not r["tag"].startswith("ours") or r.get("suffix"):
        continue
    p = r["problem"]
    log = (HERE / "logs" / f"{p}_{r['tag']}.log").read_text(errors="replace")
    m = re.findall(r"IPM prof2 setup=([0-9.]+)s IpmProf \{ n_factor: (\d+), t_factor: ([0-9.e-]+), t_factor_first: ([0-9.e-]+), n_tri: (\d+), t_tri: ([0-9.e-]+), n_kx: (\d+), t_kx: ([0-9.e-]+) \}", log)
    k = re.findall(r"IPM kkt=(\w+) nnz\(A\)=(\d+) nnz\(L\)=(\d+)", log)
    tot = re.findall(r"IPM profile total=([0-9.]+)s", log)
    if not m:
        print(f"| {p} | 内点法の計時なし (因子が大きすぎ・未収束など) |")
        continue
    s, nf, tf, tf1, nt, tt, nk, tk = (float(x) for x in m[-1])
    nf, nt, nk = int(nf), int(nt), int(nk)
    it = nf - 1
    f1 = (tf - tf1) / max(nf - 1, 1)
    tri_it = tt / max(it, 1)
    kx = tk / max(nk, 1)
    nstar = (f1 + tri_it) / kx if kx > 0 else float("nan")
    share = (tf + tt) / float(tot[-1]) if tot else float("nan")
    nnzl = int(k[0][2]) if k else 0
    ipx = "-"
    if dev:
        f = HERE / "logs" / f"{p}_{dev}.log"
        if f.exists():
            t = f.read_text(errors="replace")
            # 反復の行: Iter ... time  pivots kktiter ... (Debug の列)
            rows = re.findall(r"^\s+(\d+)\*?\s+[-0-9.e+]+\s+[-0-9.e+]+\s+[0-9.e+-]+\s+[0-9.e+-]+\s+[0-9.e+-]+\s+[0-9.]+\s+(\d+)\s+(\d+)", t, re.M)
            cut = t.find("Constructing starting basis")
            pre = [int(c) for (i, a, c) in rows if t.find(f"\n {int(i):3d}") < cut or cut < 0] if rows else []
            # 前処理の前・後は、starting basis の行の前後で分ける
            body = t.split("Constructing starting basis")
            def kk(txt):
                return [int(c) for (_, _, c) in re.findall(r"^\s+(\d+)\*?\s+[-0-9.e+]+\s+[-0-9.e+]+\s+[0-9.e+-]+\s+[0-9.e+-]+\s+[0-9.e+-]+\s+[0-9.]+\s+(\d+)\s+(\d+)", txt, re.M)]
            a, b = kk(body[0]), kk("".join(body[1:]))
            med = lambda v: sorted(v)[len(v) // 2] if v else "-"
            ipx = f"{len(a)} 反復 {med(a)} / {len(b)} 反復 {med(b)}"
    print(f"| {p} | {k[0][0] if k else '-'} | {nnzl / 1e6:.1f}M | {nnzl * 8 / 2**20:.0f} | {it} | {f1:.3f} ({tf1:.2f}) | {tri_it:.3f} | {kx * 1e3:.1f} ms | {nstar:.0f} | {share:.2f} | {ipx} |")
