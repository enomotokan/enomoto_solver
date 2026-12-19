"""triptim1 を 1 回ずつ回してログを残す: python run.py 名前 [名前 ...]。名前は {ours1|ours4}_s{種}[_{印}]・highs1・scip1。
- ours: 当方の既定 (scripts/run_miplib_benchmark.py の --worker-ours と同じ呼び方)。`ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_TRACE_INC=1` で
  標準エラーを logs/名前.log に残す。印つきの名前は EXTRA の環境変数を足す (試作の切り分け用)。
- highs1・scip1: 手元の highspy・pyscipopt (worker_highs・worker_scip、1 スレッド)。
結果は res.jsonl に 1 行足す (同じ名前の行があれば飛ばす)。1 回 600 秒、同時に 1 つ。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
MPS = WT / ".miplib_cache/triptim1.mps"
TL = int(os.environ.get("TRIP_TL", "600"))  # 切り分けの短い回は TRIP_TL で秒を変える (名前に印 tl秒 を付けて区別する)
EXTRA = {  # 印 → 足す環境変数 (切り分けのときに足す)
    "xo": {"ENOMOTO_MIP_XOLAZY_LOG": "1"},  # 根の LP の同時実行の記録 (診断のみ)
    "fv": {"ENOMOTO_MIP_FACE_VERTEX": "ab"},  # 試作: 根の LP の最適面で端数の少ない頂点を選び直す (facevertex_20261130)
    # 試作 ROOTLP_BOTH (rootlp_both_20261105) の待ちを外し、競争で負けた単体法が終わるまで待つ (原因の確かめ用)
    "both": {"ENOMOTO_MIP_ROOTLP_BOTH": "1", "ENOMOTO_T_MIP_ROOTLP_BOTH_RATIO": "1000", "ENOMOTO_T_MIP_ROOTLP_BOTH_SECS": "600"},
    "rv": {"ENOMOTO_MIP_RACEVTX": "1"},  # 試作 RACEVTX の 1 版目: 競争で負けた二段解法を裏で解き終えさせ、その頂点を丸め・RENS に使う
    "rv2": {"ENOMOTO_MIP_RACEVTX": "1"},  # RACEVTX の 2 版目: 根の終わりの LP (カット入り) をその頂点の基底から解き直してから使う
    "dbg": {"ENOMOTO_DEBUG_RACE": "1"},  # 根の LP の同時実行・順の道の記録 (診断のみ)
    "od": {"ENOMOTO_MIP_OBJSTEP_DEC": "1"},
    "od2": {"ENOMOTO_MIP_OBJSTEP_DEC": "1"},  # 同じ設定の取り直し (暫定解の後の遅れを gdb のスタックで調べる回)  # 試作 OBJSTEP_DEC: 目的の刻みを係数の 10 進表記から正確に出す (倍率の表 1000 倍までに頼らない)
    # 試作 XO_INTFIRST: クロスオーバーの基底の選択で整数の列を後ろに、押し出しで先に (根の LP の競争の記録も出す)
    "xi": {"ENOMOTO_XO_INTFIRST": "1", "ENOMOTO_MIP_XOLAZY_LOG": "1"},
    "rs": {"ENOMOTO_MIP_ROOTSEQ": "1"},  # 試作 ROOTSEQ: 基底のない大きい LP をスレッド数によらず 1 スレッドと同じ順で解く (同時実行しない)
}
OUT = D / "res.jsonl"
done = {json.loads(l)["name"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
for name in sys.argv[1:]:
    if name in done:
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    parts = name.split("_")
    if parts[0].startswith("ours"):
        th = int(parts[0][4:]); seed = int(parts[1][1:])
        env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1")
        for tag in parts[2:]:
            if not tag.startswith("tl"):
                env.update(EXTRA[tag])
        kind = "ours"
    else:
        th = 1; kind = parts[0][:-1]
    cmd = [sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{kind}", str(MPS), "--time-limit", str(TL), "--threads", str(th)]
    t0 = time.time()
    log = open(D / "logs" / f"{name}.log", "w")
    p = subprocess.run(cmd, cwd=WT, env=env, stdout=subprocess.PIPE, stderr=log, text=True, timeout=TL + 900)
    log.close()
    try:
        res = json.loads([l for l in p.stdout.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": f"crash rc={p.returncode}", "tail": p.stdout[-500:]}
    inc = []
    for l in open(D / "logs" / f"{name}.log", errors="replace"):
        if l.startswith("MIP-INC "):
            _, t, z = l.split(); inc.append([float(t), float(z)])
    with open(OUT, "a") as f:
        f.write(json.dumps({"name": name, "threads": th, "result": res, "inc": inc, "wall": round(time.time() - t0, 1),
                            "at": time.strftime("%H:%M:%S"), "nproc": os.cpu_count()}) + "\n")
    print(name, res.get("status"), res.get("objective"), res.get("first_solution_time"), flush=True)
