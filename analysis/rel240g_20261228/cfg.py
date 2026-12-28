"""rel240g の設定。BUILDS は回す版の完全なハッシュ (スレッド数ごと、HEAD5 の知らせで決めた)。"""
BUILDS = {4: "fc5a09caf12d374d14b4d60e9117d172c825f329",  # LAGDD=3・INTPROBE=a まで
          1: "8243a56b6fcdf04277963b45a262b3e5956a4d42",  # それに HEURBUD=l (1T だけで働く)
          "mem": "3d694108bb2ef603d6453aebc4bd6f127d4d82f0"}  # 4T の版に 1ee70be6fa (使えるメモリの見積もりの直し) の src だけを載せたもの (setup.sh mem が作る)
DIRS = {4: "es_rel240g", 1: "es_rel240g_t1", "mem": "es_rel240g_mem"}  # それぞれの版の作業木 (本体の隣)
PERM = 240  # frac_20261226/permute_mps.py の並べ替えの種 (これまでの分析では使っていない)
SEED, TL, GAP = 1, 600, 1e-4
# 段の順 (スレッド, 並べ替えの種。0 は元の並び)
PHASES = [(4, 0), (4, PERM), (1, 0), (1, PERM)]
