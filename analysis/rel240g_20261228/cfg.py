"""rel240g の設定。BUILD は回す版の完全なハッシュ (HEAD5 の知らせで決める)。"""
BUILD = "fc5a09caf12d374d14b4d60e9117d172c825f329"  # 4T の版 (LAGDD=3・INTPROBE=a まで)。1T は HEURBUD=l が入った版で回すので、始める前に書き換える
PERM = 240  # frac_20261226/permute_mps.py の並べ替えの種 (これまでの分析では使っていない)
SEED, TL, GAP = 1, 600, 1e-4
# 段の順 (スレッド, 並べ替えの種。0 は元の並び)
PHASES = [(4, 0), (4, PERM), (1, 0), (1, PERM)]
