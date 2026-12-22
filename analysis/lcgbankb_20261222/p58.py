"""P58 1T の b・d・ac の比べの 1 台分を回す (shards_p58.json、HEAD5 の依頼 2026-12-22)。
使い方 (リポジトリの根から): WT=<9abdf0d5d の作業木> python3 analysis/lcgbankb_20261222/p58.py <台の名前>
- 単位 (問題, 種) ごとに run.py を呼び、3 腕を続けて回す (種ごとに腕の順をずらす)。出力は res_p58_<台の名前>.jsonl。
- 済んだ (問題, 腕, 種) は run.py が飛ばすので、止めても同じコマンドで続きから回る。版の作業木の HEAD が分担表の build と違えば止まる。"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
H = sys.argv[1]
S = json.load(open(D / "shards_p58.json"))
WT = Path(os.environ.get("WT", "/home/user/es_lcgbb"))
head = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
if not head.startswith(S["build"]):
    sys.exit(f"作業木 {WT} の HEAD {head[:10]} が分担表の build {S['build']} と違う")
out = D / f"res_p58_{H}.jsonl"
for p, s in S["shards"][H]:
    r = subprocess.run([sys.executable, str(D / "run.py"), str(out), p, ",".join(S["arms"]), str(s)], env=dict(os.environ, WT=str(WT), TL=str(S["tl"])))
    if r.returncode != 0:
        sys.exit(r.returncode)
print("P58DONE")
