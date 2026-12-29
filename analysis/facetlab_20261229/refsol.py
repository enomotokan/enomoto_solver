"""前処理後の問題の良い解を HiGHS で求めて <接頭辞>_ref.txt に書く (カットが正しい解を切らないかの確かめ用): python3 refsol.py 置き場 秒 問題..."""
import sys, multiprocessing as mp
from blk import *
def one(a):
    root, tl, p = a; pre = glob.glob(f"{root}/{p}@*_x.txt")[0][:-6]
    if os.path.exists(pre + "_ref.txt"): return
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", tl); h.setOptionValue("mip_feasibility_tolerance", 1e-9); h.readModel(pre + ".mps"); h.run(); i = h.getInfo()
    if i.primal_solution_status == 2: np.savetxt(pre + "_ref.txt", h.getSolution().col_value); print(p, i.objective_function_value, i.mip_dual_bound, flush=True)
    else: print(p, "解なし", flush=True)
if __name__ == "__main__":
    with mp.Pool(int(os.environ.get("PAR", 2)), maxtasksperchild=1) as P: list(P.imap_unordered(one, [(sys.argv[1], float(sys.argv[2]), p) for p in sys.argv[3:]]))
