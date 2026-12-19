"""gsample.sh の標本を、スレッドの名前の組 (enomoto-mip-ipm-* など) ごとに、忙しい (待ちでない) スレッドの数と中身で数える。
使い方: python gthreads.py <標本> [始めの秒] [終わりの秒]。待ち = 一番上の関数が futex・syscall・poll・nanosleep・sched_yield・pthread_cond・wait など。
中身の印: 当方の関数のうち一番深いもの (std・core・rayon・alloc・faer の中は飛ばし、faer・gemm は別に印を付ける)。"""
import re, sys, collections
txt = open(sys.argv[1]).read()
lo = float(sys.argv[2]) if len(sys.argv) > 2 else 0; hi = float(sys.argv[3]) if len(sys.argv) > 3 else 1e18
WAIT = re.compile(r"futex|syscall|__GI___poll|epoll|nanosleep|sched_yield|pthread_cond|__lll_lock_wait|do_futex_wait|clock_nanosleep|__GI___wait|select|crossbeam_epoch|park")
def group(name):
    return re.sub(r"-\d+$", "", name) if name else "main"
per = collections.defaultdict(list)  # 組 -> 標本ごとの忙しい数
what = collections.defaultdict(collections.Counter)
total = collections.Counter()
ns = 0
for smp in re.split(r"^=== SAMPLE ", txt, flags=re.M)[1:]:
    t = float(smp.split("\n", 1)[0])
    if not (lo <= t <= hi): continue
    ns += 1
    busy = collections.Counter(); seen = collections.Counter()
    for th in re.split(r"^(?=Thread )", smp, flags=re.M)[1:]:
        m = re.search(r'"([^"]+)"\)?:?\s*$', th.split("\n", 1)[0]); g = group(m.group(1) if m else None)
        fr = re.findall(r"^#\d+\s+(?:0x[0-9a-f]+ in )?(\S+)", th, re.M)
        if not fr: continue
        seen[g] += 1
        if WAIT.search(fr[0]) or any(WAIT.search(f) for f in fr[:3]): continue
        busy[g] += 1
        own = next((f for f in fr if "_core::" in f and not re.search(r"_core::(std|core|alloc)", f)), fr[0])
        tag = re.sub(r"<[^<>]*>", "", re.sub(r"<[^<>]*>", "", own))
        if any("faer" in f or "gemm" in f for f in fr[:8]): tag = "[faer/gemm] " + tag
        what[g][tag[:110]] += 1
    for g in seen:
        per[g].append(busy[g]); total[g] = max(total[g], seen[g])
print(f"標本 {ns}")
for g in sorted(per, key=lambda g: -sum(per[g])):
    v = per[g]; h = collections.Counter(v)
    print(f"{g}: 本数 {total[g]}、忙しい平均 {sum(v)/len(v):.2f}、分布 {dict(sorted(h.items()))}")
    for k, c in what[g].most_common(6): print(f"    {c:4d} {k}")
