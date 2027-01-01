"""treecnt の対象 (測る前に固定、2027-01-01)。MANY = 最適値を渡してもノードが多すぎる 8 問、STUCK = 下界が動かない 17 問 (../oracle_20261231/README.md 3〜4 節)、
CTRL = P58 のうち、手元の 1T の記録 (rel240g・tickscan) で中央値 300 秒以内に解けたものを、ノード数の中央値の多い順に 15 問。"""
MANY = "graphdraw-domain n3div36 50v-10 blp-ic98 leo1 milo-v12-6-r2-40-1 supportcase42 uct-subprob".split()
STUCK = "app1-2 map10 neos-2746589-doon neos-3216931-puriri neos-3555904-turama neos-4300652-rahue neos-5107597-kakapo nexp-150-20-8-5 rd-rplusc-21 satellites2-60-fs neos-5195221-niemur satellites2-40 traininstance2 lotsize neos-3024952-loue neos-1354092 sing44".split()
CTRL = "gen-ip002 gen-ip054 mas74 supportcase26 neos5 pk1 mas76 timtab1 noswot neos-911970 eil33-2 mik-250-20-75-4 neos-1456979 qiu roll3000".split()
ALL = MANY + STUCK + CTRL
GROUP = {p: g for g, s in (("枝多", MANY), ("止まり", STUCK), ("対照", CTRL)) for p in s}
