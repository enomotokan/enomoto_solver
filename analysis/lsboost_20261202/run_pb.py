"""pbls (analysis/pbls_20261202) の 0-1 の問題で、FJ2 の正規化 (`o`・`w`) と同点の崩し (`a`) を比べる (1 スレッド・60 秒・種 1)。
python analysis/lsboost_20261202/run_pb.py [腕,...] [名札]
問題: pbls の kinds が bin の 37 問に、pbls の切り分けで NuPBO が大勝ちした int の 4 問 (comp07-2idx・comp21-2idx・30n20b8・mzzv42z) を足す。
NuPBO が大勝ちした 5 問 (chromaticindex1024-7・cod105・comp07-2idx・ex9・neos-5052403-cygnet) を先に回す。
当方の回し方は ../cpsat_20261202/worker.py の ours と同じ (履歴 ENOMOTO_MIP_TRACE_INC)。結果は res_pb_<名札>.jsonl に足し、済んだ組は飛ばす
(2 時間の上限で止まったら同じコマンドで続ける)。ソルバーは同時に 1 つ。"""
import json, os, sys, time
from pathlib import Path

D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "analysis/cpsat_20261202"))
import worker  # noqa: E402

KEY = ["chromaticindex1024-7", "cod105", "comp07-2idx", "ex9", "neos-5052403-cygnet"]
K = json.load(open(WT / "analysis/cpsat_20261202/kinds.json"))
PS = sorted({json.loads(l)["problem"] for l in open(WT / "analysis/pbls_20261202/res_s1.jsonl") if l.strip()})
BIN = [p for p in PS if K.get(p, {}).get("kind") == "bin"]
PROBS = KEY + [p for p in BIN + ["comp21-2idx", "30n20b8", "mzzv42z"] if p not in KEY]
# 腕 → 足す環境変数 (空白区切り)。hyb* は HYBRID の推奨の組 (GU3W、2026-12-03) を土台にして、`x` (局所探索の腕の FJ2 を 0-1 だけの問題で
# 全体の手間の上限で止めない) を見る
HYB = "ENOMOTO_MIP_HYBRID=elrapgtu ENOMOTO_MIP_NODEROLE=rtc ENOMOTO_MIP_LCGGAP=s"
ARMS = {"def": "", **{a: f"ENOMOTO_MIP_LSBOOST={a}" for a in ["o", "w", "a", "ow", "owa", "oa"]},
        "hyb": HYB, "hybo": HYB + " ENOMOTO_MIP_LSBOOST=o", "hybox": HYB + " ENOMOTO_MIP_LSBOOST=ox", "hybx": HYB + " ENOMOTO_MIP_LSBOOST=x"}


def main():
    arms = sys.argv[1].split(",") if len(sys.argv) > 1 else ["def", "o", "w", "owa"]
    tag = sys.argv[2] if len(sys.argv) > 2 else "1"
    out = D / f"res_pb_{tag}.jsonl"
    done = set()
    if out.exists():
        for l in out.read_text().splitlines():
            if l.strip():
                r = json.loads(l); done.add((r["problem"], r["arm"]))
    # 3 つ目の引数 (任意): 問題を絞る (コンマ区切り)
    plist = sys.argv[3].split(",") if len(sys.argv) > 3 else PROBS
    for p in plist:
        for a in arms:
            if (p, a) in done:
                continue
            os.environ["CPSAT_OURS_ENV"] = ARMS[a]
            w = time.time()
            try:
                res = worker.ours(str(WT / ".miplib_cache" / f"{p}.mps"), 60.0, 1, 1)
            except Exception as e:  # noqa: BLE001
                res = {"status": "crash", "error": repr(e)[:300]}
            with open(out, "a") as f:
                f.write(json.dumps({"problem": p, "arm": a, "result": res, "wall": round(time.time() - w, 1)}) + "\n")
            print(p, a, res.get("status"), res.get("objective"), res.get("first_solution_time"), flush=True)


if __name__ == "__main__":
    main()
