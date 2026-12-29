"""手 A の計測の並び (直列・交互) を run.py の引数として出す: python3 vlplan.py main | other
main: proteindesign 2 問 × (元, s, e) × (4T, 1T) × (種 1〜3 と並べ替え 2 通り)。並べ替えは全部の腕で ENOMOTO_MIP_REORDER=0。
同じ条件の腕を続けて走らせる。元の側は 600 秒で時間切れと分かっているので、後に回さずに同じ列に置く"""
import sys
P = ["proteindesign122trx11p8", "proteindesign121hz512p9"]; C = "/home/user/enomoto_solver/.miplib_cache/b18/"
for th in ("4", "1"):
    for cond in ("s1", "s2", "s3", "q240", "q241"):
        for p in P:
            for arm, v in (("vs", "sq"), ("org", ""), ("ve", "eq")):
                q = cond[0] == "q"; ev = ",".join(x for x in (f"ENOMOTO_MIP_VALLINK={v}" if v else "", "ENOMOTO_MIP_REORDER=0" if q else "") if x)
                print(f"{th} {arm}_{cond}|{C + p + '__' + cond + '.mps' if q else p}|ours|{1 if q else cond[1:]}|{ev}")
