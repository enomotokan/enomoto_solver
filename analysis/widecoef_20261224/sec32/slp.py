import re,sys,subprocess
S='/tmp/claude-0/s/690987479085/scratchpad/'
SL='if let Some(ms) = std::env::var("%s").ok().and_then(|v| v.parse::<u64>().ok()) { std::thread::sleep(std::time::Duration::from_millis(ms)); }\n'
for w in sys.argv[1:]:
    subprocess.run(['git','-C',S+w,'checkout','-q','--','src'],check=True)
    p=S+w+'/src/mip/mod.rs'; s=open(p).read(); a='    let orig_best = if outer_solve(&params) {'
    assert s.count(a)==1; s=s.replace(a,'    if outer_solve(&params) { '+(SL%'T_SLEEP_M').strip()+' }\n'+a); open(p,'w').write(s)
    p=S+w+'/src/mip/prechain.rs'; s=open(p).read(); s,n=re.subn(r'(?m)^(fn worker\([^\n]*\{\n)',lambda m:m[1]+'    '+SL%'T_SLEEP_W',s); assert n==1,n; open(p,'w').write(s)
    f=subprocess.run(['grep','-rl','fn restart_keeps_the_better_incumbent',S+w+'/src'],capture_output=True,text=True).stdout.split()[0]; print(f)
    s=open(f).read(); i=s.index('fn restart_keeps_the_better_incumbent'); t=s[i:]
    t=t.replace('            let r = solve_problem(&p, MipParams { rel_gap: 1e-9, threads: 4, chain_id','            eprintln!("=====ITER");\n            let r = solve_problem(&p, MipParams { rel_gap: 1e-9, threads: 4, verbose: true, chain_id',1)
    t=t.replace('            assert_eq!(r.status, MipStatus::Optimal);','            eprintln!("=====RET {:?} obj {:?} x {:?}", r.status, r.objective, r.x);\n            assert_eq!(r.status, MipStatus::Optimal);',1)
    open(f,'w').write(s[:i]+t)
