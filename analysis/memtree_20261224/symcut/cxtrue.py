import glob,json,highspy,multiprocessing as M
S='/tmp/claude-0/s/646460386404/scratchpad/'
def g(f):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',10.0); h.setOptionValue('mip_rel_gap',0.0); h.readModel(f); h.run()
    return dict(name=f.split('/')[-1][:-4],true=round(h.getInfo().objective_function_value)) if h.modelStatusToString(h.getModelStatus())=='Optimal' else None
if __name__=='__main__':
    with M.Pool(4) as p, open(S+'cxtrue.jsonl','w') as o:
        for r in p.imap(g,sorted(glob.glob(S+'cx/*.mps'))):
            if r: o.write(json.dumps(r)+'\n')
