"""stuck240 (今の既定と HiGHS 1.15.1 を 240 問で比べ、負けた問題の詰まり所を分ける) の設定。
名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。def は BUILD の既定 (ENOMOTO_ は外し、ENOMOTO_MIP_LOG=1 でログを残す)。
highs は highspy 1.15.1 (scripts/run_miplib_benchmark.py の --worker-highs、mip_rel_gap 0・random_seed = 種・parallel は既定の choose。
analysis/vshighs_20261117・losses_20261123 と同じ)。"""
BUILD = "706f24307d00596548ac80d918d1f1e829b973ff"
CFGS = {f"{s}_{th}": {} for s in ("def", "highs") for th in ("t1", "t4")}
