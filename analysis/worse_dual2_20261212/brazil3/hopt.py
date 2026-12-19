"""brazil3 で HiGHS 1.16.1 の根の再スタート (1.3% inactive) と下界 24 が、どの機構から来るかを設定を切って見る (HEAD5 の依頼 2026-12-13 の 3)。
使い方 (リポジトリの根から): python analysis/worse_dual2_20261212/brazil3/hopt.py <印> [設定=値 ...]。1T・120 秒。ログは同じ場所の hopt_<印>.log、
結果は hopt.jsonl に 1 行 (再スタートの行、再スタートの後の根の下界、最後の下界)。"""
import json, re, sys, time
from pathlib import Path
import highspy
D = Path(__file__).resolve().parent; WT = D.parents[2]
tag = sys.argv[1]; opts = dict(a.split("=", 1) for a in sys.argv[2:])
log = D / f"hopt_{tag}.log"
h = highspy.Highs()
h.setOptionValue("log_file", str(log)); h.setOptionValue("log_to_console", False)
h.setOptionValue("threads", 1); h.setOptionValue("time_limit", float(opts.pop("time_limit", 120)))
for k, v in opts.items():
    v2 = {"true": True, "false": False}.get(v, v)
    try:
        v2 = int(v2) if isinstance(v2, str) and re.fullmatch(r"-?\d+", v2) else (float(v2) if isinstance(v2, str) and re.fullmatch(r"[-0-9.e+]+", v2) else v2)
    except ValueError:
        pass
    h.setOptionValue(k, v2)
h.readModel(str(WT / ".miplib_cache" / "brazil3.mps")); t0 = time.time(); h.run(); t = time.time() - t0
txt = log.read_text()
rs = re.findall(r"^.*restarting.*$", txt, re.M)
after = txt.split("Model after restart", 1)[1] if "Model after restart" in txt else ""
m = re.search(r"^\s+0\s+0\s+0\s+[0-9.]+%\s+(\S+)", after, re.M)
info = h.getInfo()
row = {"tag": tag, "opts": dict(a.split("=", 1) for a in sys.argv[2:]), "restart_lines": rs, "root_after_restart": m.group(1) if m else None,
       "bound": info.mip_dual_bound, "objective": info.objective_function_value, "time": round(t, 1)}
with open(D / "hopt.jsonl", "a") as f:
    f.write(json.dumps(row, ensure_ascii=False) + "\n")
print(row)
