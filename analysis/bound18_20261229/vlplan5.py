"""rd-rplusc-21: 打ち切り値を最適値 165395.275295 から 0.01%・0.1%・1% 緩めても閉じるか (直列、手 A は切、4T・600 秒): python3 vlplan5.py → 1 行 = スレッド 上限秒 引数"""
C = "/home/user/enomoto_solver/.miplib_cache/b18/"; p = "rd-rplusc-21"; opt = 165395.275295
for c in ("s1", "q240", "s2"):
    for nm, x in (("001", 1e-4), ("01", 1e-3), ("1", 1e-2)):
        q = c[0] == "q"; print(f"4 600 {p}-cut{nm}_{c}|{C + p + '__q240.mps' if q else p}|ours|{1 if q else c[1:]}|ENOMOTO_MIP_VALLINK=0,ENOMOTO_MIP_CUTOFF={opt * (1 + x):.6f}" + (",ENOMOTO_MIP_REORDER=0" if q else ""))
