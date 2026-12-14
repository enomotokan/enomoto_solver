"""CUTCAP_OFF・CUTFLAT g の長い時間の比べ (HEAD5 の依頼 2026-12-13、cutgap 9.3 節、FKBv。cmp_cutcap.py を写した): python analysis/cutgap_20261213/cmp_cutcap600.py <t1|t4> [並べる数] [腕]
根のカットのループの止め方が効く型 (cutgap の R・S・L・T・C) と型 T の 15 問 × {def, cutcap, flatg} × 種 1 × 600 秒。
暫定解の時刻と値 (`ENOMOTO_MIP_TRACE_INC` の `MIP-INC 秒 値`) を行の `incs` に残す (主の積分の計算用)。結果は res_cutcap600.jsonl。
以下は cmp_cutcap.py の説明:
P58 と lcgproof の 19 問の和 + 型 T の 4 問 × {def, cutcap (ENOMOTO_MIP_CUTCAP_OFF=1), flatg (ENOMOTO_MIP_CUTFLAT=g)} × 種 (SEEDS、既定 1) × 60 秒。
結果は res_cutcap.jsonl (木に入る時刻 tree_start も)。同じ (問題, 種) の 2 腕は同じ台で続けて回す (並べる数 1 のとき)。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
TL = 600
PROBS = ["mik-250-20-75-4", "n3div36", "p200x1188c", "dano3_5", "neos17", "physiciansched3-3", "leo1", "leo2", "neos-4413714-turia",
         "radiationm40-10-02", "nexp-150-20-8-5", "neos-848589", "sing326", "thor50dday", "buildingenergy"]  # R 3・S 2・L 3・T 6・C 1
CFG = {"def": {}, "cutcap": {"ENOMOTO_MIP_CUTCAP_OFF": "1"}, "flatg": {"ENOMOTO_MIP_CUTFLAT": "g"}}  # flatg: Gzxc の CUTFLAT g (上限を越えても直前のラウンドの速さが平均以上なら続ける)
SEEDS = os.environ.get("SEEDS", "1").split()
job, par = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1
if len(sys.argv) > 3:  # 回す腕を絞る (例: def,nolub)
    CFG = {c: CFG[c] for c in sys.argv[3].split(",")}
th = job[1:]
OUT = D / os.environ.get("OUT", "res_cutcap600.jsonl")  # 別のビルドで回すときは別の名前に
done = {(r["problem"], r["cfg"], r["threads"], r.get("seed", "1")) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def run(key):
    p, c, sd = key
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env["PYTHONPATH"] = str(WT / "python")  # 子は作業木のソルバーを読む (site-packages の .pth が別の作業木を指す台がある、2026-12-13)
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED=sd, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1", **CFG[c])
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", th],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL * 3 + 120)
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        import re
        m = re.search(r"^TRSTAT: tree start outer ([0-9.]+)", pr.stderr, re.M)
        res["tree_start"] = float(m.group(1)) if m else None
        res["incs"] = [[float(a), float(b)] for a, b in re.findall(r"^MIP-INC ([0-9.eE+-]+) ([0-9.eE+-]+)", pr.stderr, re.M)]
        m2 = re.search(r"^Root cuts: objective \S+ -> (\S+),", pr.stderr, re.M)
        res["root_cut_obj"] = float(m2.group(1)) if m2 else None
    except Exception:  # noqa: BLE001
        res = {"status": "crash"}
    r = {"problem": p, "cfg": c, "threads": th, "seed": sd, "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time", "tree_start", "incs", "root_cut_obj")}, "wall": round(time.time() - t0, 1), "commit": COMMIT}
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(p, c, th, sd, res.get("status"), res.get("time"), flush=True)


# 手元にない MPS は MIPLIB の公開の置き場から取る (別の台で回すため)
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
for p in PROBS:
    if not (WT / ".miplib_cache" / f"{p}.mps").exists():
        rb.fetch(p, WT / ".miplib_cache")

# 読み込むソルバーが作業木のものかを確かめる (違えば止める)
_f = subprocess.run([sys.executable, "-c", "import enomoto_solver as m; print(m.__file__)"], cwd="/", env={**os.environ, "PYTHONPATH": str(WT / "python")}, capture_output=True, text=True).stdout.strip()
if not _f.startswith(str(WT)):
    sys.exit(f"cmp_cutcap600: 読み込むソルバー {_f} が作業木 {WT} のものでない")

with ThreadPoolExecutor(par) as ex:
    list(ex.map(run, [(p, c, sd) for sd in SEEDS for p in PROBS for c in CFG if (p, c, th, sd) not in done]))
