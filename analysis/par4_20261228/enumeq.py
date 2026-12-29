"""ENOMOTO_MIP_ENUMPAR=s の列挙の結果が既定と同じかの照合: python3 enumeq.py <版> <問題,..> <出力 jsonl>
4T・種 1・ノード 1 まで (60 秒)。既定を 2 回 (4T の揺れの目安) と s・1 を 1 回ずつ回し、列挙と探りの行 (秒・手間・スレッドの欄は除く) を比べる。
enum = 主の最初の探り P までの列挙の行 (ENUM:) と P の結果の行が一致したか (並んで動く学習の行は既定どうしでも揺れるので、これを照合に使う)、
first = 主の最初の探り P (その行を含む) までが一致したか、all = 全部の行が順も含めて一致したか、tk = 最初の P までに出た手間 (ticks) の値の並びが一致したか"""
import json, os, re, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); V, PS, O = sys.argv[1:4]
def run(p, v):
    f = next(x for x in (f"{R}/.miplib_cache/{p}.mps", f"/home/user/miplib_dl/{p}.mps") if os.path.exists(x))
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=f"/home/user/es_ab/{V}/python", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="4", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_NODE_LIMIT="1")
    if v: env["ENOMOTO_MIP_ENUMPAR"] = v
    z = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", "60", "--threads", "4"], env=env, capture_output=True, text=True, cwd="/")
    raw = [l.strip() for l in z.stderr.splitlines() if re.search(r"MIP: (ENUM:|PRBENUM|PRELCG)", l)]
    k = next((i + 1 for i, l in enumerate(raw) if "PRELCG P:" in l), len(raw))
    nz = [re.sub(r"\([0-9.]+ ?s\)?|[0-9.]+ ?s\b|ticks [0-9.e+-]+|; threads .*", "", l) for l in raw]
    return nz[:k], nz, re.findall(r"ticks ([0-9.e+-]+)", " ".join(raw[:k])), sum(int(x) for x in re.findall(r"rows redone (\d+)", z.stderr))
for p in PS.split(","):
    a = run(p, ""); r = dict(p=p, lines=len(a[1]), nfirst=len(a[0]))
    for n, v in (("def2", ""), ("s", "s"), ("one", "1")):
        b = run(p, v); E = lambda x: [l for l in x if "MIP: ENUM:" in l or "PRELCG P:" in l]
        r[n] = dict(enum=E(a[0]) == E(b[0]), enum_n=len(E(a[0])), first=a[0] == b[0], all=a[1] == b[1], tk=a[2] == b[2], redone=b[3], diff=next(([x[:200], y[:200]] for x, y in zip(E(a[0]), E(b[0])) if x != y), None))
    open(O, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, r["lines"], *[(n, r[n]["enum"], r[n]["first"], r[n]["tk"]) for n in ("def2", "s", "one")], flush=True)
