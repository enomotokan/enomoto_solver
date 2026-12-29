"""引数 q: 先に netdiversion の種 2・3 と並べ替え 240 (`eq`、害の確かめ)。引数なし: 残り全部。`eq` を既定にしたので (2026-12-29)、元の腕も札を明示する (=0)。
当たり付け (vlplan2.py) で差の出た 3 問に種 2・3 と並べ替え 240・241 (両腕 REORDER=0) を足す。続けて P58 のうち 3 組以上・不等式の形が当たる問題で悪化がないか、
最後に rd-rplusc-21 の打ち切り値つき 1 走。元と交互・直列。1 行 = スレッド 上限秒 引数。先の腕は条件ごとに入れ替える"""
import sys
C = "/home/user/enomoto_solver/.miplib_cache/b18/"
def out(p, arm, v, th, cond, tl, flip=0):
    q = cond[0] == "q"; mps = C + p + "__" + cond + ".mps" if q else p
    for a, e in (("org", "ENOMOTO_MIP_VALLINK=0"), (arm, f"ENOMOTO_MIP_VALLINK={v}"))[::-1 if flip else 1]: print(f"{th} {tl} {p}-{a}_{cond}|{mps}|ours|{1 if q else cond[1:]}|" + ",".join(x for x in (e, "ENOMOTO_MIP_REORDER=0" if q else "") if x))
if sys.argv[1:] == ["q"]:
    for k, c in enumerate(("s2", "s3", "q240")): out("netdiversion", "q", "eq", 4, c, 600, 1 - k % 2)
    sys.exit()
for k, c in enumerate(("q240", "s2", "q241", "s3")):
    if k: out("brazil3", "d", "ed", 4, c, 600, k % 2)  # q240 は済み (札を明示する前の 1 組)
    out("academictimetablesmall", "d", "ed", 4, c, 300, k % 2); out("co-100", "l", "sl", 4, c, 300, k % 2)
for p in ("drayage-100-23", "drayage-25-23", "fiber", "misc07", "mzzv42z", "neos-1456979", "neos-960392", "physiciansched6-2"): out(p, "d", "ed", 4, "s1", 300)
for p in ("blend2", "roll3000"): out(p, "l", "sl", 4, "s1", 300)
print("4 600 rd-rplusc-21-cut_s1|rd-rplusc-21|ours|1|ENOMOTO_MIP_CUTOFF=165395.275295,ENOMOTO_MIP_VALLINK=0")
