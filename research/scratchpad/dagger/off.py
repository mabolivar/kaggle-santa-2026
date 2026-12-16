import sys, pickle, json, numpy as np
sys.path.insert(0,'/tmp/claude-0/s/919499637705/scratchpad/dagger'); 
exec(open('/tmp/claude-0/s/919499637705/scratchpad/dagger/lc.py').read().split('D = [pickle')[0])
W=json.load(open('/home/user/kaggle-santa-2026/src/santa/dagger_weights.json'))
recs=pickle.load(open(sys.argv[1],'rb'))['recs']
print('n', sum('B' in d for d in recs))
for name in ['base']+sys.argv[2:]:
    w=None if name=='base' else np.array(W[name]['w'])*float(W[name].get('alpha',1))
    print(name, 'top3 %.3f'%ns['top3hit'](recs,w)[0], 'regret %.3f'%regret(recs,w))
