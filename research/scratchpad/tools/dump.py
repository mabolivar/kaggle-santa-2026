import json,sys,os,glob
src,dst=sys.argv[1],sys.argv[2]
for d in sorted(os.listdir(src)):
    for f in glob.glob(os.path.join(src,d,'*.ipynb')):
        nb=json.load(open(f))
        out=[]
        for i,c in enumerate(nb.get('cells',[])):
            s=c['source']; s=''.join(s) if isinstance(s,list) else s
            out.append(f"\n##### CELL {i} [{c['cell_type']}]\n{s}")
            for o in c.get('outputs',[]):
                t=o.get('text') or o.get('data',{}).get('text/plain') or ''
                t=''.join(t) if isinstance(t,list) else t
                if t: out.append("--- OUTPUT ---\n"+t[:6000])
        open(os.path.join(dst,d+'.txt'),'w').write('\n'.join(out))
    m=os.path.join(src,d,'kernel-metadata.json')
    if os.path.exists(m):
        j=json.load(open(m)); print(d, '| ds:',j.get('dataset_sources'),'| ks:',j.get('kernel_sources'),'| gpu',j.get('enable_gpu'))
