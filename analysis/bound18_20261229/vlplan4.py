"""3 組以上の形の害 (P58 の neos-1456979・mzzv42z) と、rd-rplusc-21 の打ち切り値の効きの確かめ (直列・交互、両腕とも札を明示): python3 vlplan4.py → 1 行 = スレッド 上限秒 引数"""
C = "/home/user/enomoto_solver/.miplib_cache/b18/"
def one(p, arm, e, cond, tl):
    q = cond[0] == "q"; print(f"4 {tl} {p}-{arm}_{cond}|{C + p + '__' + cond + '.mps' if q else p}|ours|{1 if q else cond[1:]}|{e}" + (",ENOMOTO_MIP_REORDER=0" if q else ""))
for k, c in enumerate(("s2", "s3", "q240")):
    for p in ("neos-1456979", "mzzv42z"):
        for a, e in (("d", "ENOMOTO_MIP_VALLINK=ed"), ("org", "ENOMOTO_MIP_VALLINK=0"))[::1 - 2 * (k % 2)]: one(p, a, e, c, 300)
for c in ("s1", "q240", "s2", "s3"):
    one("rd-rplusc-21", "org", "ENOMOTO_MIP_VALLINK=0", c, 600)
    if c != "s1": one("rd-rplusc-21", "cut", "ENOMOTO_MIP_VALLINK=0,ENOMOTO_MIP_CUTOFF=165395.275295", c, 600)
