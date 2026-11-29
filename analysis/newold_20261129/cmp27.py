"""旧い既定 (cd10d12f7) の、11-27 の 240 問 (analysis/combo3_20261126/s2 の def_t1・def_t4、同じ版) との突き合わせ (親の依頼):
python analysis/newold_20261129/cmp27.py → 標準出力。
同じ版を別の機械・別の時刻で回した差 (機械の違いと道筋の揺れ) を見る。combo3 s2 の def_tN を「new_tN」、newold の old_tN を「old_tN」と名を付け替えて
summ.py に渡す (比は 11-27 / 11-29、1 より小さければ 11-27 の回が速い)。summ.py の原因の欄は前の比べの注記なので、ここでは読まない。"""
import glob, json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
TMP = D / "cmp27_tmp.jsonl"
with open(TMP, "w") as w:
    for f in sorted(glob.glob(str(D.parent / "combo3_20261126" / "s2" / "res_s*.jsonl"))):
        for l in open(f):
            if not l.strip(): continue
            r = json.loads(l)
            if r["cfg"] in ("def_t1", "def_t4"):
                r["cfg"] = "new_" + r["cfg"].split("_")[1]; w.write(json.dumps(r) + "\n")
    for f in sorted(glob.glob(str(D / "res_s*.jsonl"))):
        for l in open(f):
            if not l.strip(): continue
            r = json.loads(l)
            if r["cfg"].startswith("old_"):
                w.write(json.dumps(r) + "\n")
out = subprocess.run([sys.executable, str(D / "summ.py"), str(TMP)], capture_output=True, text=True).stdout
TMP.unlink()
print("比は 11-27 (combo3 s2 の def、cd10d12f7) / 11-29 (newold の old、cd10d12f7)。表の「既定」は 11-29、「new」は 11-27 と読む。\n")
print(out)
