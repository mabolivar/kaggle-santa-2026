import sys, time
sys.path.insert(0,'/home/user/kaggle-santa-2026/src')
from santa.io import load_puzzles, load_submission
from santa.verify import check_program
from santa import path_relinking as PR
from santa import backward_demand as BD
from santa.solver import Planner
from santa.cheapest_next import tree_cost
R='/home/user/kaggle-santa-2026/'
puz={p.id:p for p in load_puzzles(R+'data/puzzles.csv')}
v8=load_submission(R+'submissions/v8.csv')

def tree_defs(node,out):
    if isinstance(node,int): return
    op,l,r,v=node
    if v in out: return
    out[v]=(op, l if isinstance(l,int) else l[3], r if isinstance(r,int) else r[3])
    tree_defs(l,out); tree_defs(r,out)

def replan_pass(p,cur,roots,starts,cands,deadline,budget=300):
    """one pass of single-value ruin&recreate; returns improved defs"""
    improved=0
    for v in cands:
        if time.time()>deadline: break
        if v not in cur: continue
        # closure with v as a leaf
        K=PR.closure(cur,roots,starts|{v})
        if len(K)+1>=len(cur): continue          # v's exclusive cone is just v: only 0-cost would help
        Kset=set(K)
        # descendants of v
        users={}
        for x in K:
            _,a,b=cur[x]; users.setdefault(a,[]).append(x); users.setdefault(b,[]).append(x)
        D=set(); st=[v]
        while st:
            x=st.pop()
            for y in users.get(x,()):
                if y not in D: D.add(y); st.append(y)
        S=(Kset-D)|starts
        node=Planner(S,p.value_limit,budget=budget,beam=3).plan(v)
        c=tree_cost(node)
        if len(K)+c<len(cur):
            nd={x:cur[x] for x in K}; tree_defs(node,nd)
            order=PR.closure(nd,roots,starts)
            if order is not None and len(order)<len(cur):
                cur={x:nd[x] for x in order}; improved+=1
    return cur,improved

if __name__=='__main__':
    tot8=totr=0
    for pid in sys.argv[1:]:
        p=puz[pid]; starts=set(p.starting_values); roots=[t for t in p.targets if t not in starts]
        d,pos=PR.lift(p,v8[pid]); cur={x:d[x] for x in PR.closure(d,roots,starts,pos)}
        c0=len(cur); t0=time.time(); dl=t0+float(20)
        hist=[c0]
        for it in range(3):
            cur,imp=replan_pass(p,cur,roots,starts,sorted(roots,reverse=True),dl)
            hist.append(len(cur))
            if not imp: break
        prog=PR.realise(p,cur,[pos])
        n=check_program(p,prog) if prog else None
        tot8+=len(v8[pid]); totr+=(n or len(v8[pid]))
        print(pid,'v8',len(v8[pid]),'lift',c0,'RR',hist,'emit',n,f'{time.time()-t0:.1f}s',flush=True)
    print('TOTAL',tot8,totr,f'{100*(tot8-totr)/tot8:.2f}%')
