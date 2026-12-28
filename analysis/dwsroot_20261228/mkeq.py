"""spp0.py が見つけた行を等式にした問題を書く: python3 mkeq.py 入力.mps 出力.mps (spp0.py を中で走らせる)"""
import sys, subprocess, re, os
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "spp0.py")).read(); a, b = sys.argv[1:3]; sys.argv = ["spp0.py", a, "120"]
exec(src)
for i in up: h.changeRowBounds(i, 1., 1.)
lp2 = h.getLp(); lp2.integrality_ = [highspy.HighsVarType.kInteger if v else highspy.HighsVarType.kContinuous for v in I]; h.passModel(lp2); h.writeModel(b)
