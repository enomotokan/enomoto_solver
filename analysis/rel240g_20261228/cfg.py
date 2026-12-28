"""rel240g の設定。BUILDS は回す版の完全なハッシュ (スレッド数ごと、HEAD5 の知らせで決めた)。"""
BUILDS = {4: "fc5a09caf12d374d14b4d60e9117d172c825f329",  # LAGDD=3・INTPROBE=a まで
          1: "2d4d39de5429b0b67d5c7a9de4236619d903fd56",  # 12-28 17:59 に替えた (元は 8243a56b6)。kumeu の下界の誤りの直しが入った版。4T の版とは既定の違いがほかにもある (README「版の差」)
          "mem": "3d694108bb2ef603d6453aebc4bd6f127d4d82f0"}  # 4T の版に 1ee70be6fa (使えるメモリの見積もりの直し) の src だけを載せたもの (setup.sh mem が作る)
DIRS = {4: "es_rel240g", 1: "es_rel240g_t1", "mem": "es_rel240g_mem"}  # それぞれの版の作業木 (本体の隣)
PERM = 240  # frac_20261226/permute_mps.py の並べ替えの種 (これまでの分析では使っていない)
SEED, TL, GAP = 1, 600, 1e-4
# 段の順 (スレッド, 並べ替えの種。0 は元の並び)
# ほかの台へ移した問題 {(分担, 段): [問題]}。元の台の run.py は飛ばし、移した先は `run.py K --phases=段 --moved=1` で res_sKm.jsonl に書く
MOVED = {(2, 1): ["savsched1", "ns1760995", "highschool1-aigio", "gfd-schedulen180f7d50m30k18", "timtab1", "mc11", "buildingenergy", "map10", "bab6"]}  # 12-28 17:40、分担 2 (2.30GHz の台) → GU3W (2.10GHz)
PHASES = [(4, 0), (4, PERM), (1, 0), (1, PERM)]
