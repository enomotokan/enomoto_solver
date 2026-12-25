# kn.sh "種,.." FEASABS つまみ=値 : 値が正しい種・違う種を 1 行に
r=$(env ENOMOTO_T_MIP_FEASABS=$2 ${3//,/ } timeout 200 python3 /tmp/claude-0/s/690987479085/scratchpad/viol.py $1 2>/dev/null | grep -a ^seed | python3 -c "
import sys
T={11020:508150.8264,12054:45669.37625,6021:-146214.0636,4140:-146176.785,2864:184618.2696,8653:412867.4152,11066:-210681.085,11653:-468285.2025,11739:381424.6379,12094:190263.2275,12943:-40664.48863,13120:14518.15,14195:22534.15032,15170:592581.1025,15573:1036984.065}
o=[]
for l in sys.stdin:
    _,s,st,z=l.split(); s=int(s); z=None if z=='None' else float(z)
    o.append(f'{s}'+('=' if st=='optimal' and z is not None and z<=T[s]+2e-6*abs(T[s]) else 'x' if st=='optimal' else '('+st+')'))
print(' '.join(o))")
echo "$2 $3: $r"
