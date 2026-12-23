"""今夜の既定 4 つを一つずつ戻す比べの作業表を作る (HEAD5 の依頼、2026-12-23、GU3W)。
python3 gen.py
- 前の比べ tonight4_20261223 (4 つを全部戻す n4_pre 対 先端の既定 n4_post、80512c86df) の 1T で「動いた」問題
  (種 1・2 のどちらかで pre と post の状態・ノード数・目的値が違い、秒も違う問題。両方時間切れの組は外す。
  tonight4 の ana.py の「動いた問題 30 問」と同じ) を拾う。
- 腕は 4 本の表に分ける。各表は post (環境変数なし、札 ob{x}_post) と、その 1 つだけを戻した形 (札 ob{x}_pre) の 2 本ずつ:
  p = ENOMOTO_MIP_PLSB=gxu (PLSB を外したのを戻す・Ewwj)、h = RHDIVE=o (GZRx)、w = RR2FIX=0 (GcYE)、b = PRBSIMPLE=fcn + IBYLD=0 (Eug)。
- 1T・300 秒・種 1・2。同じ (問題, 種) の 2 本は続けて回す。版は 80512c86df。
- 回し方: ../dynparam_20261223/run_dc.py jobs_{x}.json res_{x}_{台}.jsonl <作業木>。集計は python3 ana.py res_*.jsonl。"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
T4 = D.parent / "tonight4_20261223"
S = {}
for f in ("res_t1_A_GU3W.jsonl", "res_t1_B_FKBv.jsonl"):
    for l in open(T4 / f):
        r = json.loads(l); x = r["result"]; ok = x.get("status") == "optimal"
        S.setdefault(r["problem"], {}).setdefault(r["seed"], {})[r["tag"].rsplit("_", 1)[1]] = (
            x.get("time") if ok else r["tl"], ok, x.get("nodes"), x.get("objective"))
moved = sorted(p for p, ss in S.items() if any(v["pre"][1:] != v["post"][1:] and v["pre"][0] != v["post"][0] for v in ss.values()))
assert len(moved) == 30, len(moved)
ARMS = {"p": {"ENOMOTO_MIP_PLSB": "gxu"}, "h": {"ENOMOTO_MIP_RHDIVE": "o"}, "w": {"ENOMOTO_MIP_RR2FIX": "0"},
        "b": {"ENOMOTO_MIP_PRBSIMPLE": "fcn", "ENOMOTO_MIP_IBYLD": "0"}}
est = sum(v[a][0] for p in moved for v in S[p].values() for a in ("pre", "post"))
for x, env in ARMS.items():
    J = []
    for s in (1, 2):
        for p in moved:
            J.append([p, "ours", s, 300, f"ob{x}_pre", env]); J.append([p, "ours", s, 300, f"ob{x}_post", {}])
    json.dump(J, open(D / f"jobs_{x}.json", "w"))
print(len(moved), "問", moved)
print(f"1 表の見込み (tonight4 の 1T の pre+post の秒の和): {est/3600:.1f} 時間")
