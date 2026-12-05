"""run.py の結果 (res*.jsonl) とログから、段ごとの時間の表を作る。使い方: python summ.py res.jsonl [res1.jsonl ...]
当方 (ours<T>): 前処理 (presolve_end)、設定 (IPM prof2 の setup: Aᵀ・正規方程式か拡大系の組み立て・並べ替え・記号分解)、
  その内訳の METIS の秒、反復の数、数値分解 (回数・秒・1 回目の秒)、三角の代入 (回数・秒)、反復改良の K·x (秒)、
  内点法のそのほか、クロスオーバー (ipm_end から simplex_end まで、押し出し・基底・Megiddo・仕上げ)。
IPX (ipx<T>): HiGHS の前処理の後の大きさ、内点法の秒 (最後の反復の行の時刻)、全体 (Runtime)、クロスオーバー (全体 − 内点法)、
  押し出しの数、反復の数。"""
import json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent


def ours(r):
    log = (HERE / "logs" / f"{r['problem']}_{r['tag']}{r.get('suffix', '')}.log").read_text(errors="replace")
    ev = dict((k, v) for k, v in r.get("events", []))
    d = {"t": r.get("t"), "st": r.get("status")}
    m = re.findall(r"IPM kkt=(\w+) nnz\(A\)=(\d+) nnz\(L\)=(\d+) flops=([0-9.e+]+)", log)
    if m:
        d["kkt"], d["nnzA"], d["nnzL"], d["flops"] = m[0][0], int(m[0][1]), int(m[0][2]), float(m[0][3])
    d["metis"] = sum(float(x) for x in re.findall(r"\(METIS ([0-9.]+)s\)", log))
    d["switch"] = len(re.findall(r"IPM kkt=", log)) - 1
    m = re.findall(r"IPM prof2 setup=([0-9.]+)s IpmProf \{ n_factor: (\d+), t_factor: ([0-9.e-]+), t_factor_first: ([0-9.e-]+), n_tri: (\d+), t_tri: ([0-9.e-]+), n_kx: (\d+), t_kx: ([0-9.e-]+) \}", log)
    if m:
        s, nf, tf, tf1, nt, tt, nk, tk = m[-1]
        d.update(setup=float(s), nf=int(nf), tf=float(tf), tf1=float(tf1), nt=int(nt), tt=float(tt), tk=float(tk))
    m = re.findall(r"IPM profile total=([0-9.]+)s", log)
    if m:
        d["ipm_total"] = float(m[-1])
    m = re.findall(r"IPM end status=(\w+) iters=(\d+)", log)
    if m:
        d["ipm_st"], d["iters"] = m[-1][0], int(m[-1][1])
    if "IPM factor too large" in log:
        d["too_large"] = True
    d["presolve"] = ev.get("presolve_end")
    if "ipm_end" in ev and "xo_ipm_start" in ev:
        d["ipm_wall"] = ev["ipm_end"] - ev["xo_ipm_start"]
    if "ipm_end" in ev and "simplex_end" in ev:
        d["xo"] = ev["simplex_end"] - ev["ipm_end"]
        steps = [k for k in ("primal_push_end", "dual_push_end", "basis_end", "megiddo_end", "xo_vertex_accepted", "cleanup_end") if k in ev]
        prev, parts = ev["ipm_end"], []
        for k in steps:
            parts.append(f"{k.replace('_end', '').replace('xo_vertex_accepted', 'vertex')} {ev[k] - prev:.1f}")
            prev = ev[k]
        parts.append(f"rest {ev['simplex_end'] - prev:.1f}")
        d["xo_parts"] = ", ".join(parts)
    return d


def ipx(r):
    log = (HERE / "logs" / f"{r['problem']}_{r['tag']}{r.get('suffix', '')}.log").read_text(errors="replace")
    d = {"t": r.get("t"), "st": r.get("status"), "iters": r.get("ipm_iters"), "xo_iters": r.get("xo_iters"), "simplex_iters": r.get("simplex_iters")}
    it = re.findall(r"^\s+(\d+)\*?\s+[-0-9.e+]+\s+[-0-9.e+]+\s+[0-9.e+-]+\s+[0-9.e+-]+\s+[0-9.e+-]+\s+([0-9.]+)\s*$", log, re.M)
    if it:
        d["ipm_wall"] = float(it[-1][1])
    m = re.findall(r"Runtime:\s+([0-9.]+)s", log)
    if m:
        d["ipx_total"] = float(m[-1])
        if "ipm_wall" in d:
            d["xo"] = d["ipx_total"] - d["ipm_wall"]
    m = re.findall(r"IPX model has (\d+) rows, (\d+) columns and (\d+) nonzeros", log)
    if m:
        d["size"] = "x".join(m[-1])
    m = re.findall(r"Number of (dual|primal) pushes required:\s+(\d+)", log)
    d["pushes"] = " / ".join(f"{a} {b}" for a, b in m)
    m = re.findall(r"Number of dense columns:\s+(\d+)", log)
    if m:
        d["dense"] = int(m[-1])
    m = re.findall(r"Status crossover:\s+(\S+)", log)
    if m:
        d["xo_st"] = m[-1]
    return d


def f(v, nd=1):
    return "-" if v is None else (f"{v:.{nd}f}" if isinstance(v, float) else str(v))


rs = []
for a in sys.argv[1:]:
    rs += [json.loads(l) for l in open(a)]
probs = list(dict.fromkeys(r["problem"] for r in rs))
print("## 当方 (内点法 + クロスオーバー)\n")
print("| 問題 | T | 状態 | 全体 | 前処理 | 設定 (METIS) | 系 | nnz(L) | 演算量 | 反復 | 分解 回/秒 (1 回目) | 代入 回/秒 | K·x 秒 | 内点法そのほか | クロスオーバー (内訳) |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for p in probs:
    for r in rs:
        if r["problem"] != p or not r["tag"].startswith("ours"):
            continue
        if "error" in r:
            print(f"| {p} | {r['tag'][4:]} | 失敗: {r['error'][:80]} |"); continue
        d = ours(r)
        other = d["ipm_total"] - d["setup"] - d["tf"] - d["tt"] - d["tk"] if "ipm_total" in d and "setup" in d else None
        print(f"| {p} | {r['tag'][4:]}{r.get('suffix', '')} | {d['st']}{' (因子が大きすぎ)' if d.get('too_large') else ''} | {f(d['t'])} | {f(d.get('presolve'))} | {f(d.get('setup'))} ({f(d.get('metis'))}) | {d.get('kkt', '-')}{' 切替' + str(d['switch']) if d.get('switch', 0) > 0 else ''} | "
              f"{d.get('nnzL', 0) / 1e6:.1f}M | {d.get('flops', 0):.1e} | {d.get('iters', '-')} | {d.get('nf', '-')}/{f(d.get('tf'))} ({f(d.get('tf1'), 2)}) | {d.get('nt', '-')}/{f(d.get('tt'))} | {f(d.get('tk'))} | {f(other)} | {f(d.get('xo'))} ({d.get('xo_parts', '-')}) |")
print("\n## HiGHS 1.15.1 IPX (run_crossover on、presolve 既定)\n")
print("| 問題 | T | 状態 | 全体 | 前処理の後の大きさ (行x列x非零) | 密な列 | 反復 | 内点法の秒 (前処理の後) | クロスオーバー | 押し出し | クロスオーバーの状態 | 後の単体法の反復 |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
for p in probs:
    for r in rs:
        if r["problem"] != p or not r["tag"].startswith("ipx"):
            continue
        if "error" in r:
            print(f"| {p} | {r['tag'][3:]} | 失敗: {r['error'][:80]} |"); continue
        d = ipx(r)
        print(f"| {p} | {r['tag'][3:]}{r.get('suffix', '')} | {d['st']} | {f(d['t'])} | {d.get('size', '-')} | {d.get('dense', '-')} | {d.get('iters')} | {f(d.get('ipm_wall'))} | {f(d.get('xo'))} | {d.get('pushes') or '-'} | {d.get('xo_st', '-')} | {d.get('simplex_iters')} |")
