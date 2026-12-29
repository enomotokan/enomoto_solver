"""根の LP の下界の打ち切り (ENOMOTO_MIP_ROOTLP_BDSTOP) の回帰: gfd・neos-950242 の型 (目的が粗い格子で、始めの解が最適で、根の LP の途中の下界で閉じる
被覆など) の小さい問題を札の有無で解き、状態・値・下界が合うこと。ギャップの指定と打ち切り値の指定の腕も含む (scripts/mip_fuzz_rootbd.py)。"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "mip_fuzz_rootbd.py"


@pytest.mark.parametrize("threads", [1, 4])
def test_root_bound_stop_keeps_the_answers(threads, tmp_path):
    # LCG が先に閉じると根の LP の途中に下界が届く場面にならないので切る
    env = dict(os.environ, ENOMOTO_MIP_ROOTLCG="0", ENOMOTO_MIP_NO_PRESOLVE="1")
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "80", "--threads", str(threads), "--jobs", "2", "--log", str(tmp_path)],
        env=env, capture_output=True, text=True, timeout=600,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    closed = {m[1]: int(m[2]) for m in re.finditer(r"^(\w+) bd=1: .*根を閉じた求解 (\d+)", r.stdout, re.M)}
    assert set(closed) == {"exact", "gap", "cut"}, r.stdout
    assert all(v > 0 for v in closed.values()), r.stdout
