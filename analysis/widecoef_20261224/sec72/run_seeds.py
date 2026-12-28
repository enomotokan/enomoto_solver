import sys; a=sys.argv[1:]; sys.argv=["x","1","--wide"]; sys.path[:0]=['/tmp/claude-0/s/690987479085/scratchpad/wtn/analysis/control30_20261228']
import fuzz_switch as f
print("R",*[(s,f.ours(f.gen(int(s)))) for s in a])
