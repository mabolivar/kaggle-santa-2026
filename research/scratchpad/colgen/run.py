import sys, json, glob, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa import colgen
from santa.verify import check_program
R='/home/user/kaggle-santa-2026/'
ids=sys.argv[1].split(','); T=float(sys.argv[2]); modes=sys.argv[3].split(','); out=sys.argv[4] if len(sys.argv)>4 else None
P={p.id:p for p in load_puzzles(R+'data/puzzles.csv')}
names=['v12','v11_pr','star_match','mitm_fast','bd_search','v10','v8']+sorted(g.split('/')[-1][:-4] for g in glob.glob(R+'submissions/vr128*.csv'))
subs={}
for f in names:
    try: subs[f]=load_submission(R+f'submissions/{f}.csv')
    except Exception as e: print('skip',f,e)
rows=[]
for i in ids:
    p=P[i]; pool=[s[i] for s in subs.values() if i in s]
    row={'id':i,'v12':len(subs['v12'][i]),'lens':{f:len(s[i]) for f,s in subs.items() if i in s},'n':len(set(p.targets)-set(p.starting_values)),'a':min(len(x) for x in pool)}
    for m in modes:
        st={}
        prog=colgen.improve(p,pool,T,stats=st,mode=m)
        check_program(p,prog); assert len(prog)<=row['a']
        row[m]=len(prog); row[m+'_st']={k:v for k,v in st.items()}
        print(i,m,len(prog),json.dumps(st,default=str),flush=True)
    rows.append(row)
if out: json.dump(rows,open(out,'w'),default=str)
