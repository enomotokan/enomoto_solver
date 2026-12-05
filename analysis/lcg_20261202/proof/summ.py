"""最後の証明の段の LCG の診断の集計: python summ.py → 標準出力 (res.jsonl・shape.json・objlat.txt を読む)。
問題ごとに目的の形と、設定 (def・cbp・cut) ごとの状態・時間・根の下界 → 終わりの下界 (既知の最適値 z* との差の割合)、
LCG の秒・引いた回数・当たり・衝突・閉じたか・目的と打ち切りの行の伝播 (矛盾/締め)・受け取った双対証明の行が効いた数。"""
import json, re
from pathlib import Path
from cfg import OPT
D = Path(__file__).resolve().parent
R = {}
for l in (D / "res.jsonl").read_text().splitlines():
    if l.strip():
        r = json.loads(l); R[(r["problem"], r["cfg"].rsplit("_", 1)[0])] = r
SH = json.loads((D / "shape.json").read_text())
LAT = {}
for l in (D / "objlat.txt").read_text().splitlines():
    m = re.match(r"(\S+) OBJLAT_DIAG (\{.*\})", l)
    if m: LAT[m.group(1)] = json.loads(m.group(2))
print("| 問題 | 目的の列 (0-1/整数/連続) | 係数の種類 | 刻み (前処理後) | 全体の列 (0-1/整数/連続) |\n|---|---|---:|---|---|")
for p in OPT:
    s = SH.get(p, {}); o = s.get("obj_cols", {}); a = s.get("all_cols", {})
    print(f"| {p} | {o.get('bin')}/{o.get('int')}/{o.get('cont')} | {s.get('obj_distinct')} | {LAT.get(p, {}).get('step')} | {a.get('bin')}/{a.get('int')}/{a.get('cont')} |")
def gap(b, z): return None if not isinstance(b, (int, float)) else (z - b) / max(1.0, abs(z))
print("\n| 問題 | 設定 | 状態 | 秒 | 根の下界の差 → 終わりの差 (/max(1,|z*|)) | LCG 秒 | 引いた/当たり | LCG 衝突 | 閉じた | 目的の行 矛盾/締め | 証明の行 受/矛盾/締め |\n|---|---|---|---:|---|---:|---|---:|---|---|---|")
for p, z in OPT.items():
    for c in ("def", "cbp", "cut"):
        r = R.get((p, c))
        if not r: continue
        x = r["result"]; s = x.get("share") or {}
        g0, g1 = gap(x.get("root_bound"), z), gap(x.get("bound"), z)
        f = lambda v: "-" if v is None else f"{v:.2e}"
        print(f"| {p} | {c} | {x.get('status')} | {x.get('time') or r['tl']:.0f} | {f(g0)} → {f(g1)} | {s.get('lcg_secs', 0):.1f} | {s.get('pulls', 0):.0f}/{s.get('hits', 0):.0f} | {s.get('lcg_conflicts', 0):.0f} | {'はい' if s.get('lcg_closed') else '-'} | {s.get('obj_conf', 0):.0f}/{s.get('obj_tight', 0):.0f} | {s.get('rows_in', 0):.0f}/{s.get('row_conf', 0):.0f}/{s.get('row_tight', 0):.0f} |")
