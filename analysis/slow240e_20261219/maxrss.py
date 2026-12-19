import subprocess, resource, sys, os, signal
ka = float(os.environ.get("KILL_AFTER", "0") or 0)
p = subprocess.Popen(sys.argv[1:])
try:
    rc = p.wait(timeout=ka if ka > 0 else None)
except subprocess.TimeoutExpired:
    subprocess.run(["pkill", "-KILL", "-P", str(p.pid)]); p.kill(); rc = p.wait()
    print("KILLED_AFTER", ka, file=sys.stderr)
print(f"MAXRSS_KB {resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss}", file=sys.stderr)
sys.exit(rc)
