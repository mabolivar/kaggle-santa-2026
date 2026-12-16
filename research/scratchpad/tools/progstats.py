import json,sys,re,csv,io,gzip,base64,collections,math
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
csv.field_size_limit(10**9)
nb=json.load(open(sys.argv[1]))
s=nb['cells'][2]['source']; s=''.join(s) if isinstance(s,list) else s
m=re.search(r"b64decode\(\((.*?)\)\)\)",s,re.S)
b64=''.join(re.findall(r"'([A-Za-z0-9+/=]+)'",m.group(1)))
data=gzip.decompress(base64.b64decode(b64)).decode('utf-8-sig')
open(sys.argv[2],'w').write(data)   # scratch only: analysis reference, never a submission
pub={r['id']:[tuple(i) for i in json.loads(r['program'])] for r in csv.DictReader(io.StringIO(data))}
P={p.id:p for p in load_puzzles('/home/user/kaggle-santa-2026/data/puzzles.csv')}
ours=load_submission('/home/user/kaggle-santa-2026/submissions/v11.csv')
OP={'+':lambda a,b:a+b,'-':lambda a,b:a-b,'*':lambda a,b:a*b,'/':lambda a,b:a//b}
def rows(p,prog):
    reg=list(p.starting_values)+[None]*(48-len(p.starting_values)); out=[]
    for op,i,j,d in prog:
        v=OP[op](reg[i],reg[j]); out.append((v,op,reg[i],reg[j])); reg[d]=v
    return out
def stats(sub,name):
    ops=collections.Counter(); tops=collections.Counter(); n=0; dup=0; fan=collections.Counter(); helpers=0;hb=collections.Counter()
    t_from_t=0; nt=0; depthsum=0; small=0; tuse=0
    for pid,p in P.items():
        R=rows(p,sub[pid]); T=set(p.targets); S=set(p.starting_values)
        seen=set(S); use=collections.Counter(); dep={v:0 for v in S}
        for v,op,a,b in R:
            ops[op]+=1; n+=1
            if v in seen: dup+=1
            use[a]+=1
            if b!=a: use[b]+=1
            dep[v]=min(dep.get(v,10**9),1+max(dep[a],dep[b]))
            if v in T and v not in seen:
                tops[op]+=1; nt+=1
                if a in T or b in T: t_from_t+=1
            elif v not in seen:
                helpers+=1; hb[min(v.bit_length()//10*10,60)]+=1
                if v<(1<<16): small+=1
            seen.add(v)
        for v,op,a,b in R:
            if v not in T: fan[min(use[v],5)]+=1
            else: tuse+= (use[v]>0)
        depthsum+=max(dep.values())
    print(f'--- {name}: n={n} dup={dup} helpers={helpers} ({helpers/nt:.2f}/target) small<2^16={small} targets_used_as_operand={tuse}/{nt}')
    print('  ops',{k:round(v/n,3) for k,v in ops.items()},' target-producing ops',{k:round(v/nt,3) for k,v in tops.items()})
    print('  target built from another target operand:',round(t_from_t/nt,3),' mean DAG depth',round(depthsum/1000,1))
    tot=sum(fan.values()); print('  helper fan-out dist',{k:round(v/tot,3) for k,v in sorted(fan.items())})
    print('  helper bits',{k:v for k,v in sorted(hb.items())})
stats(pub,'public frontier 124.8k'); stats(ours,'ours v11')
