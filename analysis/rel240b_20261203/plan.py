"""分担表を作る (analysis/rel240_20261202/plan.py を問題ごとの組に直したもの): python analysis/rel240b_20261203/plan.py [分担の数 (既定 12)] → shards.json。
- 240 問 × {1, 4 スレッド} × {v021, def, sms} × 種 1、上限 600 秒 = 1440 行 (sms は働く問題だけ解く)。
- sms (new_def + ENOMOTO_MIP_SMS=p) も全問 × {1, 4 スレッド} を表に入れるが、run.py が各台で先に SMS=p の検出だけを短く走らせ、
  位置の行を足さない問題では解かずに "sms_inactive" の行を残す (new_def と同じ道、README 2 節)。見積りは検出の 30 秒
  (scan_sms.jsonl で働くと分かっている問題だけ解く時間)。
- 同じ問題の回 (設定 × 1T・4T) は同じ分担で続けて回す (組。同じ (問題, 種) の構成を同じ機械で測るため)。組の中の設定の順は組の通し番号で回す。
- 見積り: analysis/rel240_20261202 の同じ (問題, スレッド) の実時間 (wall)。v021 は v021 の行、def・sms は def の行。行がなければ 630 秒。
- 組を見積りの大きい順に、そのとき (積んだ見積り / 機械の速さ) がいちばん小さい分担へ入れる (LPT)。機械の速さは分担 0 (GGo5、
  ほかの機械より 20〜25% 遅い) だけ 0.8、ほかは 1。"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
K = int(sys.argv[1]) if len(sys.argv) > 1 else 12
SPEED = [0.8] + [1.0] * (K - 1)
TL, SEED = 600, 1
PR = json.loads((D / "problems.json").read_text())["all"]
SCAN = D / "scan_sms.jsonl"
SMS = set()
if SCAN.exists():
    for l in SCAN.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if any(t[2] > 0 for t in r["sms"]): SMS.add(r["problem"])
W = {}
for f in glob.glob(str(D.parent / "rel240_20261202" / "res_s*.jsonl")):
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r.get("wall") and r["cfg"].split("_")[0] in ("v021", "def"):
                W[(r["problem"], r["cfg"])] = r["wall"]
def est(p, c, th):
    if c == "sms" and p not in SMS: return 30.0 if th == 1 else 0.0
    return W.get((p, f"{'v021' if c == 'v021' else 'def'}_t{th}"), TL + 30.0)
units = []
for i, p in enumerate(PR):
    CF = ["v021", "def", "sms"]
    cf = CF[i % len(CF):] + CF[:i % len(CF)]
    runs = [[p, f"{c}_t{th}", SEED, TL] for th in (1, 4) for c in cf]
    units.append((sum(est(p, c, th) for th in (1, 4) for c in cf), runs))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(K)]; load = [0.0] * K
for w, runs in units:
    k = min(range(K), key=lambda j: (load[j] + w) / SPEED[j])
    sh[k] += runs; load[k] += w
known = sum(1 for p in PR for th in (1, 4) if (p, f"def_t{th}") in W)
json.dump({"shards": sh, "est_hours": [round(x / 3600, 2) for x in load], "speed": SPEED, "known_units": known, "sms_problems": sorted(SMS)}, open(D / "shards.json", "w"))
print(f"{K} 分担、{sum(len(s) for s in sh)} 回 (sms の問題 {len(SMS)})、見積りのある (問題, スレッド) {known} / {2 * len(PR)}")
print("分担ごとの見積り (時間、速さ 1 の機械で):", [round(x / 3600, 2) for x in load], "計", round(sum(load) / 3600, 1))
