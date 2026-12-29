"""結果の表: python3 summ.py 結果.jsonl [腕] [all]  (all で上がらなかった問題も出す)"""
import json, sys, collections
from pathlib import Path
R = [json.loads(l) for l in open(Path(__file__).resolve().parent / sys.argv[1])]; arm = sys.argv[2] if len(sys.argv) > 2 else "row"; al = "all" in sys.argv
R = [r for r in R if r["arm"] == arm]; g = lambda v: "—" if v is None else f"{v:.8g}"
print("| 問題 | 刻み | (a) 根の下界 | 秒 | (b) 示せた下界 | 秒 T | (c) 既定を T 秒 | 既定 300 秒 | 最適値 | 当たった段 | 試し (外れ) | 判定 |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
for r in sorted(R, key=lambda r: (not r.get("win"), not r.get("B", 0) > (r.get("L") or 0), r["problem"])):
    t = r.get("tries", []); up = r.get("B") is not None and r["B"] > r["L"]
    if not (up or al): continue
    j = "**はっきり効く**" if r.get("win") and (r.get("close") or 0) >= .05 else "効く" if r.get("win") else "上がるが (c) 以下" if up else r.get("end", "") if not t else "上がらない"
    print("|", " | ".join([r["problem"], g(r.get("step")), g(r.get("L")), g(r.get("t0")), g(r.get("B")), g(round(r.get("T", 0), 1)), g(r.get("c")) + ("*" if r.get("c_status") == "optimal" else ""), g(r.get("c300")) + ("*" if r.get("c300_status") == "optimal" else ""), g(r.get("opt")), "".join(x["stage"] for x in t) or "—", f"{len(t)} ({sum(not x['ok'] for x in t)})", j]), "|")
c = collections.Counter(r.get("end") for r in R); print("\n終わり方:", dict(c)); T = [r for r in R if r.get("tries")]
print("試した問題", len(T), "/ 上がった", sum(r["B"] > r["L"] for r in T), "/ 効く", sum(bool(r.get("win")) for r in T), "/ はっきり効く", sum(bool(r.get("win")) and (r.get("close") or 0) >= .05 for r in T), "/ 誤り", sum("WRONG" in r for r in R))
print("当たりの段 (試しの数):", dict(collections.Counter(x["stage"] for r in T for x in r["tries"] if x["ok"])), " 最初の試しの段 (問題の数):", dict(collections.Counter(r["tries"][0]["stage"] or "外れ" for r in T)), " LCG まで回して外れ:", sum(not x["ok"] and x["conf"] is not None for r in T for x in r["tries"]), " 解が見つかって外れ:", sum(not x["ok"] and x["sol"] for r in T for x in r["tries"]))
G = lambda r: max(1e-4 * abs(r["B"]), 1e-6)   # 参考 (判定の線には使わない): (a)・(c)・既定 300 秒のどれよりも上の問題
x = [r["problem"] for r in T if r.get("win") and r.get("c300") is not None and r.get("c300_status") != "optimal" and r["B"] - max(r["L"], r["c"], r["c300"]) > G(r)]
print("参考: 既定 300 秒の下界よりも上", len(x), " ".join(x))
