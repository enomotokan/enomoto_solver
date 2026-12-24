#!/usr/bin/env python3
"""ENOMOTO_MIP_SUBCOMPACT=1 (入、札 sc_on) と既定 (切、札 sc_off) の比べを集計する。

使い方: python3 sum_sc.py res_a.jsonl [res_b.jsonl ...]
  集計は ../shiftreg_20261223/sum_noise.py を札だけ替えて使う (比 (秒+10)・95% 区間・同じ道筋を 1 と数えた比・
  mc11/timtab1/noswot を除いた比・解けた数・食い違い・大きく動いた問題)。表の def は切、n16 は入と読む。
  加えて、種が 2 つ以上あれば、すべての種で同じ向きに 1.25 倍以上動いた問題を出す。
"""
import json, math, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shiftreg_20261223"))
import sum_noise  # noqa: E402

sum_noise.A, sum_noise.B = "sc_off", "sc_on"
BIG = 1.25
# FMjE の種 2 (run.py の形) は札が off/on なので、読むときに sc_off/sc_on へ読み替える
RENAME = {"off": "sc_off", "on": "sc_on"}
_load = sum_noise.load


def load(paths):
    d = _load(paths)
    return {k: {RENAME.get(t, t): r for t, r in v.items()} for k, v in d.items()}


sum_noise.load = load


def same_dir(paths):
    d = sum_noise.load(paths)
    per = {}
    for (p, s), v in d.items():
        if sum_noise.A in v and sum_noise.B in v:
            a, b = v[sum_noise.A], v[sum_noise.B]
            tl = a["tl"]
            ta, tb = min(a["result"]["time"], tl), min(b["result"]["time"], tl)
            per.setdefault(p, {})[s] = (tb + 10) / (ta + 10)
    seeds = sorted({s for v in per.values() for s in v})
    if len(seeds) < 2:
        return
    print(f"すべての種 ({seeds}) で同じ向きに {BIG} 倍以上動いた問題 (入/切):")
    for p, v in sorted(per.items()):
        if len(v) == len(seeds) and (all(r >= BIG for r in v.values()) or all(r <= 1 / BIG for r in v.values())):
            print(f"  {p:22s} " + " ".join(f"種 {s} {v[s]:.2f}" for s in seeds))


if __name__ == "__main__":
    sum_noise.main(sys.argv[1:])
    same_dir(sys.argv[1:])
