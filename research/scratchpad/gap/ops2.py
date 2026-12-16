exec(open('ops.py').read().split("k=d.groupby")[0].replace("print(t)","").replace("print(c,(t.v16-t.pub).to_dict())",""))
x=d[d.cls=='independent'].groupby(['tgt','kind','src']).size().unstack(); print(x)
