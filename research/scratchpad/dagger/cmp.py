import json,sys
D='/tmp/claude-0/s/919499637705/scratchpad/dagger/'
a=json.load(open(D+f'val_{sys.argv[1]}.json'))
for t in sys.argv[2:]:
    b=json.load(open(D+f'val_{t}.json'))
    W=sum(b[k]<a[k] for k in a);L=sum(b[k]>a[k] for k in a)
    print(t, sum(b.values()), f'vs {sys.argv[1]} {sum(a.values())}: {(sum(b.values())/sum(a.values())-1)*100:+.2f}% W/L {W}/{L}')
