"""tn (timtab1・rout・noswot の off と rk、種 1〜3、1T・300 秒) の表: python analysis/rowkeep_20261222/tn_sum.py
秒 T = ノード N × 1 ノードあたりの反復 I × 1 反復あたりの秒 S (S = T / (N I)) とみて、off → rk の秒の差を
ln の比で 3 つに分ける (ノードの分 = (T_rk − T_off) × ln(N_rk/N_off) / ln(T_rk/T_off)、ほかも同じ。3 つの和は差に一致する)。
あわせて ROWKEEP の c̄ と、プールのラウンドで戻した行の数・分離でまた加わった行の数 (c̄ に入らない戻り) を出す。"""
import gzip, json, math, re
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for l in (D / "res_tn_GGo5.jsonl").read_text().splitlines():
    if l.strip():
        e = json.loads(l); R[(e["problem"], e["cfg"], e["seed"])] = e["result"]


def lg(p, c, s):
    f = D / "logs_tn" / f"{p}_{c}_s{s}.log.gz"
    L = gzip.open(f, "rt").read().splitlines() if f.exists() else []
    ts = [l for l in L if l.startswith("TICKSUM")]
    tk = dict(re.findall(r"(\w+)=([\d.e+]+)", ts[-1])) if ts else {}
    rb = [l for l in L if "REBUILD_DIAG" in l]
    rk = [l for l in L if l.startswith("MIP: ROWKEEP stats")]
    g = lambda pat: (float(m[1]) if (m := re.search(pat, rk[-1])) else None) if rk else None
    return {"lpit": float(tk.get("lpit", 0)), "builds": float(tk.get("builds", 0)), "lu": float(tk.get("lu", 0)), "total": float(tk.get("total", 0)),
            "rb_secs": float(re.search(r"secs ([\d.]+)", rb[-1])[1]) if rb else 0.0, "cbar": g(r"cbar ([\d.e+-]+)"), "rounds": g(r"rounds ([\d.]+)"),
            "back": g(r"rows back ([\d.]+)"), "resep": g(r"re-separated ([\d.]+)"), "returned": g(r"\| returned ([\d.]+)"), "removed": g(r"\| removed ([\d.]+)")}


print("| 問題 | 種 | off 秒 | rk 秒 | ノード off → rk | 反復/ノード off → rk | 1 反復 µs off → rk | 差の内訳 秒 (ノード / 反復/ノード / 1 反復) | LU 分解 off → rk | 標準形 秒 off → rk |")
print("|---|---|---|---|---|---|---|---|---|---|")
tot = [0.0, 0.0, 0.0]
for p in ("timtab1", "rout", "noswot"):
    for s in (1, 2, 3):
        a, b = R.get((p, "off_t1", s)), R.get((p, "rk_t1", s))
        if a is None or b is None: continue
        la, lb = lg(p, "off_t1", s), lg(p, "rk_t1", s)
        Ta, Tb = a["time"], b["time"]; Na, Nb = max(a["nodes"], 1), max(b["nodes"], 1)
        Ia, Ib = la["lpit"] / Na, lb["lpit"] / Nb
        Sa, Sb = Ta / la["lpit"], Tb / lb["lpit"]
        d = Tb - Ta; L = math.log(Tb / Ta) if Tb != Ta else 1.0
        parts = [d * math.log(Nb / Na) / L, d * math.log(Ib / Ia) / L, d * math.log(Sb / Sa) / L] if Tb != Ta else [0, 0, 0]
        for k in range(3): tot[k] += parts[k]
        st = lambda r: "" if r["status"] == "optimal" else " (TL)"
        print(f"| {p} | {s} | {Ta:.1f}{st(a)} | {Tb:.1f}{st(b)} | {Na} → {Nb} | {Ia:.1f} → {Ib:.1f} | {1e6*Sa:.1f} → {1e6*Sb:.1f} | "
              f"{parts[0]:+.1f} / {parts[1]:+.1f} / {parts[2]:+.1f} | {la['builds']:.0f} → {lb['builds']:.0f} | {la['rb_secs']:.2f} → {lb['rb_secs']:.2f} |")
print(f"\n- 9 組の和: ノードの分 {tot[0]:+.1f} 秒、1 ノードあたりの反復の分 {tot[1]:+.1f} 秒、1 反復の重さの分 {tot[2]:+.1f} 秒")
print("\nrk の c̄ と戻り (プールのラウンドで戻した行は c̄ の観測に入る。分離でまた加わった行は入らない):\n")
print("| 問題 | 種 | 外した行 | 戻った (分離で再び) | ラウンド | ラウンドで戻した行 | c̄ |")
print("|---|---|---|---|---|---|---|")
for p in ("timtab1", "rout", "noswot"):
    for s in (1, 2, 3):
        if (p, "rk_t1", s) not in R: continue
        l = lg(p, "rk_t1", s)
        print(f"| {p} | {s} | {l['removed']:.0f} | {l['returned']:.0f} ({l['resep']:.0f}) | {l['rounds']:.0f} | {l['back']:.0f} | {l['cbar']:.3e} |")
