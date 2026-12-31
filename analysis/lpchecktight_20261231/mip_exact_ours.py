import sys,re; sys.path[:0]=["scripts"]
import highspy, lp_fuzz_wide as w
src=open("analysis/widecoef_20261224/exact_fix.py").read().split("if __name__")[0]
src=re.split(r"\n(?=seed\b|p *=|k *=|s *=|S *=|import sys;)",src.replace("os.path.dirname(os.path.abspath(__file__))",'"analysis/widecoef_20261224"'))[0]
exec(src[:src.rindex("return")+src[src.rindex("return"):].index("\n")] if False else src)

for k in map(int,sys.argv[1:]):
    p=w.gen(k,True); st,o,x=w.ours(p); print("P",k,st,o,"整数を固定した厳密値",exact(p,x) if x else None)
