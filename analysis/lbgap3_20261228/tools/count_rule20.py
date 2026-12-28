"""HiGHS 1.16.1 の前処理で、規則 20 (Dual-fixing probing) を切ると前処理の後の列・2 値の列の数が変わる問題を数える (mod011 の (a)、2026-12-28)。
使い方: python3 count_rule20.py 名前の一覧.txt 結果.jsonl (問題は .miplib_cache/<名>.mps、続きから。前処理は 1 問 120 秒まで)"""
import json, sys
from pathlib import Path
import highspy
C = Path(__file__).resolve().parents[3] / ".miplib_cache"; out = Path(sys.argv[2])
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
def pre(p, off):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("time_limit", 120.0); h.setOptionValue("presolve_rule_off", off)
    h.readModel(str(C / f"{p}.mps")); st = h.presolve(); pm = h.getPresolvedLp()
    return dict(status=h.modelStatusToString(h.getModelStatus()), rows=pm.num_row_, cols=pm.num_col_, ints=sum(1 for t in pm.integrality_ if t == highspy.HighsVarType.kInteger))
for p in open(sys.argv[1]).read().split():
    if p in done: continue
    try: r = dict(problem=p, on=pre(p, 0), off20=pre(p, 1 << 20))
    except Exception as e: r = dict(problem=p, err=str(e)[:200])  # noqa: BLE001
    open(out, "a").write(json.dumps(r) + "\n"); print(r, flush=True)
