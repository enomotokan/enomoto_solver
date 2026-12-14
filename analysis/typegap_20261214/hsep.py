"""(analysis/worse_dual2_20261212/brazil3/hsep.py の写し。結果は typegap の hsep.jsonl・hsep_logs/ に書く。GtBL 2026-12-14)
HiGHS 1.16.1 に族別の数え (SEPCNT) と切り替え (HIGHS_SEP_OFF) を足した版で解く (HEAD5 の依頼 2026-12-13、型 C の調べ)。
手を入れた所: highs/mip/HighsSeparation.cpp の separationRound (implied bound・clique・tableau・path・mod-k・machine schedule の各分離器の前後で
カットのプールの本数の差を数え、`HIGHS_SEP_LOG` で標準エラーに出す。`HIGHS_SEP_OFF=impl,clique,tab,path,modk,msched` でその族を呼ばない)。
手を入れた highspy は別の venv に入れて使う (計測の highspy は触らない)。差分は hsep.patch。
`HSEP_OPTS=名前=値,...` で HiGHS の設定を足す。`HSEP_ROOT=1` で根だけ (mip_max_nodes=1、cutgap と同じ)。使い方: <venv の python> analysis/worse_dual2_20261212/brazil3/hsep.py <問題> <印> [秒] (HIGHS_SEP_OFF は環境変数で)。結果は hsep.jsonl、ログは hsep_<問題>_<印>.log.gz"""
import gzip, json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
(D / "hsep_logs").mkdir(exist_ok=True)
p, tag = sys.argv[1], sys.argv[2]; tl = float(sys.argv[3]) if len(sys.argv) > 3 else 120.0
code = r'''
import highspy, sys
h = highspy.Highs(); h.setOptionValue("log_to_console", True); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", float(sys.argv[2]))
import os
if os.environ.get("HSEP_ROOT"): h.setOptionValue("mip_max_nodes", 1)
for kv in filter(None, os.environ.get("HSEP_OPTS", "").split(",")):
    k, v = kv.split("=")
    h.setOptionValue(k, {"true": True, "false": False}.get(v, v))
h.readModel(sys.argv[1]); h.run(); i = h.getInfo()
print("RESULT", i.mip_dual_bound, i.objective_function_value, i.mip_node_count, flush=True)
'''
env = dict(os.environ, HIGHS_SEP_LOG="1", OMP_NUM_THREADS="1")
pr = subprocess.run([sys.executable, "-c", code, str(WT / ".miplib_cache" / f"{p}.mps"), str(tl)], capture_output=True, text=True, env=env)
txt = pr.stdout + "\n" + pr.stderr
with gzip.open(D / "hsep_logs" / f"hsep_{p}_{tag}.log.gz", "wt") as f:
    f.write(txt)
sep = [l for l in pr.stderr.splitlines() if l.startswith("SEPCNT")]
fam = ["impl", "clique", "tab", "path", "modk", "msched"]
tot = {k: 0 for k in fam}
for l in sep:
    for k in fam:
        tot[k] += int(re.search(rf" {k} (\d+)", l).group(1))
res = re.search(r"RESULT (\S+) (\S+) (\S+)", pr.stdout)
row = {"problem": p, "tag": tag, "off": os.environ.get("HIGHS_SEP_OFF", ""), "opts": os.environ.get("HSEP_OPTS", ""), "rounds": len(sep), "new_cuts": tot,
       "bound": float(res.group(1)) if res else None, "objective": float(res.group(2)) if res else None, "nodes": int(res.group(3)) if res else None,
       "root_only": bool(os.environ.get("HSEP_ROOT")), "restart": [l for l in txt.splitlines() if "restarting" in l or "Restarting" in l][:4]}
with open(D / "hsep.jsonl", "a") as f:
    f.write(json.dumps(row) + "\n")
print(row)
