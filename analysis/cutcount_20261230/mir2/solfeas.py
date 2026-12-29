"""検査に渡した解が、ソルバーの解く問題で本当に実行可能かを確かめる: python3 solfeas.py <出力.json> <並列>
(neos17 は列の対応がずれて実行可能でない解を渡しており、今の生成器のカットまで「切った」と数えていた)"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[3]; SOL, INST = Path(os.environ["MIR2_SOL"]), Path(os.environ["MIR2_INST"])
def one(f):
    p = f.stem; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=os.environ["MIR2_LIB"], OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DEBUG_SOL=str(f), PYTHONUNBUFFERED="1")
    q = subprocess.Popen([sys.executable, str(R / "scripts/enomoto_mip_cli.py"), str(INST / f"{p}.mps.gz"), "--time-limit", "300", "--threads", "1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace", env=env)
    r = None
    for l in q.stderr:
        m = re.search(r"MIP_DEBUG_SOL: (?:reduced|\(no presolve\)) objective (\S+) feasible (\w+)", l)
        if m: r = (m[2] == "true", m[1]); break
    q.kill(); q.wait(); return p, r
with ThreadPoolExecutor(int(sys.argv[2])) as ex: d = dict(ex.map(one, sorted(SOL.glob("*.txt"))))
Path(sys.argv[1]).write_text(json.dumps(d, ensure_ascii=False, indent=0) + "\n")
print("実行可能", sum(bool(v and v[0]) for v in d.values()), "実行可能でない", [k for k, v in d.items() if v and not v[0]], "表示なし", [k for k, v in d.items() if not v])
