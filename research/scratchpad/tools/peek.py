import json,sys
nb=json.load(open(sys.argv[1])); i=int(sys.argv[2]); a=int(sys.argv[3]); b=int(sys.argv[4])
s=nb['cells'][i]['source']; s=''.join(s) if isinstance(s,list) else s
print(len(s)); print(s[a:b])
