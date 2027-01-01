"""書き出しの済んだ問題について、使う 5 回 (等間隔、ana.py と同じ選び方) だけ残してほかの .bin を消す (ディスクの節約)。python3 prune.py <置き場>"""
import glob, json, os, sys
from pathlib import Path
import numpy as np
D = Path(__file__).resolve().parent; S = Path(sys.argv[1])
for p in {json.loads(l)["problem"] for l in open(D / "dump.jsonl")}:
    f = sorted(glob.glob(glob.escape(str(S / p)) + "_[0-9][0-9][0-9].bin"))
    if len(f) > 5: [os.remove(x) for i, x in enumerate(f) if i not in set(np.linspace(0, len(f) - 1, 5).round().astype(int).tolist())]
