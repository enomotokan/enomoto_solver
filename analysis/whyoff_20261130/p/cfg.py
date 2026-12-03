"""WHYOFF の直し 2 つ (analysis/whyoff_20261130 5 節) の P の設定。名前が _t1 で終われば 1 スレッド、そうでなければ 4 スレッド (run.py の TH)。
- i: `ENOMOTO_MIP_ALNS=1bi` (ALNS の 1 スレッドの予算 b を、経過の差分ごとに積む。4 スレッドでは予算 b を使わないので道筋は既定と同じはず)。
- k: `ENOMOTO_MIP_NRA_K2Y=1` (木の中の再スタートの判定 K・R の nra_k2_tight に、持ち込みと同じ `3` の絞りを掛ける)。
- ik: 両方。
- P (plan.py → shards.json): MIPLIB の 58 問 × 種 1〜3 × PLAN、60 秒。同じ (問題, 種) の設定は同じ分担で続けて解く。"""
I = {"ENOMOTO_MIP_ALNS": "1bi"}
K = {"ENOMOTO_MIP_NRA_K2Y": "1"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"i_{th}"] = dict(I)
    CFGS[f"k_{th}"] = dict(K)
    CFGS[f"ik_{th}"] = {**I, **K}
P1 = {1: ("i", I, True, True, "whyoff_20261130/p"), 2: ("k", K, True, True, "whyoff_20261130/p"), 3: ("ik", {**I, **K}, True, True, "whyoff_20261130/p")}
PLAN = [f"{c}_{th}" for th in ("t1", "t4") for c in ("def", "i", "k", "ik")]
# 親の指示 (2026-11-30): まず {def, ik} × {1T, 4T} の 696 回 (PLANA、4 分担 → shards_A.json)。i・k 単独は ik に害が出たときだけ
PLANA = [f"{c}_{th}" for th in ("t1", "t4") for c in ("def", "ik")]
# 8 節: 外す強さを実測の比で決める試作 x (`ENOMOTO_MIP_NODEROWS_ADAPT=r0k23px`)。{def, x} × {1T, 4T} (PLANX → shards_X.json)
X = {"ENOMOTO_MIP_NODEROWS_ADAPT": "r0k23px"}
for th in ("t1", "t4"):
    CFGS[f"x_{th}"] = dict(X)
P1[4] = ("x", X, True, True, "whyoff_20261130/p")
PLANX = [f"{c}_{th}" for th in ("t1", "t4") for c in ("def", "x")]
# 9 節: 外した行が戻る割合で外す強さを決める試作 u (案 1、`ENOMOTO_MIP_NODEROWS_ADAPT=r0k23pu`)。{def, u} × {1T, 4T} (PLANU → shards_U.json)。
# def は DEGEN_BRANCH=l の既定化 (c28e8a3f8) の後の既定で取り直す
U = {"ENOMOTO_MIP_NODEROWS_ADAPT": "r0k23pu"}
for th in ("t1", "t4"):
    CFGS[f"u_{th}"] = dict(U)
P1[5] = ("u", U, True, True, "whyoff_20261130/p")
PLANU = [f"{c}_{th}" for th in ("t1", "t4") for c in ("def", "u")]
