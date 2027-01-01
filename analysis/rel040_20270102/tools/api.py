import sys,inspect,json
sys.path.insert(0,sys.argv[1]+"/python")
import enomoto_solver as e
from enomoto_solver import _core
out={}
def sig(f):
    try: return str(inspect.signature(f))
    except Exception: return getattr(f,"__text_signature__",None) or "?"
def walk(pfx,o,depth=0):
    for n in sorted(vars(o)) if not isinstance(o,list) else o:
        if n.startswith("_") and not (n.startswith("__") and depth and n not in("__module__","__dict__","__weakref__","__doc__","__firstlineno__","__static_attributes__")): continue
        v=getattr(o,n); k=f"{pfx}.{n}"
        if inspect.ismodule(v):continue
        if inspect.isclass(v):
            out[k]="class "+sig(v)+(" fields="+json.dumps({a:str(b) for a,b in getattr(v,"__annotations__",{}).items()}) if getattr(v,"__annotations__",None) else "")
            if depth==0: walk(k,v,1)
        elif callable(v): out[k]="def "+sig(v)
        elif isinstance(v,property): out[k]="property "+str(getattr(v.fget,"__annotations__",{}).get("return"))
        else: out[k]=type(v).__name__+(" "+repr(v)[:80] if depth==0 else "")
walk("enomoto_solver",e); walk("_core",_core)
out["__all__"]=str(sorted(getattr(e,"__all__",[])))
json.dump(out,open(sys.argv[2],"w"),indent=1,sort_keys=True,ensure_ascii=False)
