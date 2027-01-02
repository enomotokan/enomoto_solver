"""これまでに誤った種を、版の既定と CONGFIX=0、1T・4T と上限の秒 (30・60・10・なし) を変えて解いて正しい値と比べる: known.py <版>"""
import os, subprocess, sys; from pathlib import Path
K = [("m", 10267, -253978), ("m", 11204, -257832), ("m", 27571, -562521), ("m", 34304, -1529323), ("n", 10606, 43), ("n", 1286, -279), ("n", 753, -12), ("n", 2678, -97), ("n", 128, -124), ("c", 1263, 73), ("x", 1513, -30), ("r", 1915, -45624), ("r", 2079, -25778), ("r", 23941, -47480), ("i", 5286, -2322477)]; v = sys.argv[1]; H = Path(__file__).resolve().parent
if len(sys.argv) > 2:
    sys.path[:0] = [f"/home/user/rel040/{v}/python", str(H)]; from enomoto_solver import _core; from xf import gen, mps
    for t, s, z in K:
        for th, tl in ((1, 30.0), (1, 60.0), (1, 10.0), (1, None), (4, 30.0), (4, None)): m = _core.PyModel(); m.read_mps((H.parent / "xf/cong_round_1513.mps").read_text() if t == "x" else (H.parents[1] / f"preswap_20270102/ratio/ratio_{s}.mps").read_text() if t == "r" else mps(gen(t, s))); q = m.solve(None, False, tl, None, None, th); ok = q["status"] == "optimal" and abs(q["objective"] - z) < min(1e-2, 1e-6 * abs(z)); print(sys.argv[2], t, s, f"{th}T", f"上限 {tl}", q["status"], q["objective"], "正" if ok else f"誤 (正しい値 {z})", flush=True)
    os._exit(0)
o = "".join(subprocess.run([sys.executable, __file__, v, n], env={**os.environ, **e}, capture_output=True, text=True, cwd="/").stdout for n, e in (("既定", {}), ("CONGFIX=0", {"ENOMOTO_MIP_CONGFIX": "0"})))
print(o, v, "正", o.count("正\n"), "誤", o.count("誤 ("), "(全部で", 12 * len(K), ")")
