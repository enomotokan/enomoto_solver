import subprocess,sys,os,time
a=time.time(); q=subprocess.Popen(["timeout","120",sys.executable,"/home/user/es_mg/analysis/wallclock_20261225/unb/unb.py",sys.argv[1],sys.argv[2]],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
o=q.stdout.read().split(); _,st,ru=os.wait4(q.pid,0); print(" ".join(o[1:]),"rc",st>>8,round(time.time()-a,1),"秒",ru.ru_maxrss//1024,"MB")
