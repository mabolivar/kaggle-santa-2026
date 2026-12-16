import json,sys,os,glob
src,dst,maxcode=sys.argv[1],sys.argv[2],int(sys.argv[3])
for d in sorted(os.listdir(src)):
    for f in glob.glob(os.path.join(src,d,'*.ipynb')):
        nb=json.load(open(f)); out=[]
        for i,c in enumerate(nb.get('cells',[])):
            s=c['source']; s=''.join(s) if isinstance(s,list) else s
            if c['cell_type']=='markdown': out.append(f"\n## CELL {i} [md]\n{s[:8000]}")
            else:
                out.append(f"\n## CELL {i} [code len={len(s)}]\n{s[:maxcode]}")
                for o in c.get('outputs',[]):
                    t=o.get('text') or ''
                    t=''.join(t) if isinstance(t,list) else t
                    if t: out.append("--- OUT ---\n"+t[:1500])
        open(os.path.join(dst,d+'.md.txt'),'w').write('\n'.join(out))
