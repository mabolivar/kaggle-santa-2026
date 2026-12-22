// Joint destroy / deep exact repair operator over the value DAG.
// stdin: limit ns s.. nt t.. nv (v op a b)*nv   seed time_s plateau(0/1) deep(0/1)
// stdout: final order lines "v op a b", then STATS line.
#include <bits/stdc++.h>
using namespace std;
typedef unsigned long long u64; typedef __int128 i128;
static u64 LIM; static int NREG=48;
struct Tab{ struct S{u64 k;int c;}; vector<S> t; u64 mask; size_t used=0; int sh;
  void init(int lg){t.assign(1ull<<lg,{0,0});mask=(1ull<<lg)-1;used=0;sh=64-lg;}
  inline size_t h(u64 k)const{return (k*0x9E3779B97F4A7C15ull)>>sh;}
  inline int get(u64 k)const{size_t i=h(k);while(true){const S&s=t[i];if(s.k==k)return s.c;if(s.k==0)return 0;i=(i+1)&mask;}}
  inline void inc(u64 k,int d){size_t i=h(k);while(true){S&s=t[i];if(s.k==k){s.c+=d;return;}if(s.k==0){s.k=k;s.c=d;used++;return;}i=(i+1)&mask;}}
};
static Tab P1,INA; static vector<u64> AV;
static inline void pairop(u64 a,u64 b,int d){
  u64 s=a+b; if(s<=LIM) P1.inc(s,d);
  i128 p=(i128)a*b; if(p<=(i128)LIM) P1.inc((u64)p,d);
  if(a>b)P1.inc(a-b,d); else if(b>a)P1.inc(b-a,d);
  if(a%b==0)P1.inc(a/b,d); if(a!=b&&b%a==0)P1.inc(b/a,d);
}
static void addv(u64 x){ for(u64 a:AV)pairop(x,a,1); pairop(x,x,1); AV.push_back(x); INA.inc(x,1);} 
static void delv(u64 x){ auto it=find(AV.begin(),AV.end(),x); AV.erase(it); for(u64 a:AV)pairop(x,a,-1); pairop(x,x,-1); INA.inc(x,-1);} 
static inline bool inA(u64 x){return INA.get(x)>0;}
static inline bool der(u64 x){return P1.get(x)>0;}
static void rebuild(){ vector<u64> v=AV; AV.clear(); P1.init(20); INA.init(12); for(u64 x:v)addv(x);} 
// inverse candidates h for goal g with partner w
static inline int invs(u64 g,u64 w,u64*o){int n=0;
  if(g>w)o[n++]=g-w; if(g+w<=LIM)o[n++]=g+w; if(w>g)o[n++]=w-g;
  if(g%w==0)o[n++]=g/w; if((i128)g*w<=(i128)LIM)o[n++]=g*w; if(w%g==0)o[n++]=w/g; return n;}
struct Def{char op;u64 a,b;};
static unordered_map<u64,Def> defs; static unordered_map<u64,double> posm; static vector<u64> ord; static vector<u64> starts,targets; static unordered_set<u64> sset,tset;
static mt19937_64 rng;
static long long nodes,nodeLim; static unordered_set<u64> visited;
static vector<u64> trail; static vector<int> formsUsed; // form tags
static int FORM1=0,FORM2S=0,FORM2D=0;
static void tadd(u64 x){addv(x);trail.push_back(x);} 
static void undoTo(size_t m){while(trail.size()>m){delv(trail.back());trail.pop_back();}}
static bool deepOn=false; static int KMAX=7;
static bool rec(int budget,vector<u64>&G,vector<u64>&N,int depth,int&tag){
  size_t m0=trail.size(); size_t n0=N.size();
  vector<u64> rem;
  while(true){rem.clear();bool ch=false;for(u64 g:G){if(inA(g))continue;if(der(g)){tadd(g);ch=true;}else rem.push_back(g);} if(!ch)break;}
  if(rem.empty())return true;
  if(budget==0||++nodes>nodeLim){undoTo(m0);return false;}
  // candidates
  unordered_map<u64,int> c1,c2; u64 o[8];
  vector<u64> avl=AV;
  for(u64 g:rem){ unordered_set<u64> seen;
    for(u64 w:avl){int n=invs(g,w,o);for(int i=0;i<n;i++){u64 h=o[i];if(h==0||h>LIM||inA(h))continue;if(!seen.insert(h).second)continue;
      if(der(h))c1[h]++; else if(budget>=2)c2[h]++;}}
    // self forms
    if(g%2==0){u64 h=g/2;if(!inA(h)&&seen.insert(h).second){if(der(h))c1[h]++;else if(budget>=2)c2[h]++;}}
    u64 r=(u64)sqrtl((long double)g);for(u64 q=(r>0?r-1:0);q<=r+1;q++)if(q>1&&q*q==g&&!inA(q)&&seen.insert(q).second){if(der(q))c1[q]++;else if(budget>=2)c2[q]++;}
  }
  struct C{int serve;int cost;u64 h;u64 c;int t;};
  vector<C> cs;
  for(auto&kv:c1)cs.push_back({kv.second,1,kv.first,0,1});
  for(auto&kv:c2){ bool sh=kv.second>=2; if(!sh&&!(deepOn&&depth<=1))continue;
    // find inner c with h = c op w2 (w2 in avail), der(c)
    u64 h=kv.first; int cnt=0;
    for(u64 w:avl){int n=invs(h,w,o);for(int i=0;i<n;i++){u64 c=o[i];if(c==0||c>LIM||inA(c))continue;if(der(c)){cs.push_back({kv.second,2,h,c,sh?2:3});if(++cnt>=3)goto nxt;}}}
    nxt:;
  }
  // order: serve desc, cost asc, random tiebreak
  shuffle(cs.begin(),cs.end(),rng);
  stable_sort(cs.begin(),cs.end(),[](const C&a,const C&b){ if(a.serve!=b.serve)return a.serve>b.serve; return a.cost<b.cost;});
  int M= depth==0?40:(depth==1?14:8);
  int tried=0;
  for(auto&c:cs){ if(tried>=M)break; if(c.cost>budget)continue;
    vector<u64> nn=N; nn.push_back(c.h); if(c.cost==2)nn.push_back(c.c); sort(nn.begin(),nn.end());
    u64 hs=1469598103934665603ull; for(u64 x:nn){hs^=x;hs*=1099511628211ull;} hs^=nn.size()*0x9E37ull;
    if(!visited.insert(hs).second)continue; tried++;
    size_t m1=trail.size();
    if(c.cost==2){tadd(c.c);N.push_back(c.c);} tadd(c.h);N.push_back(c.h);
    int tg=c.t;
    if(rec(budget-c.cost,G,N,depth+1,tg)){tag=max(tag,c.t);return true;}
    undoTo(m1);N.resize(n0);
    if(nodes>nodeLim)break;
  }
  undoTo(m0);N.resize(n0);return false;
}
// scheduling
static bool schedule(const unordered_map<u64,Def>&d,vector<u64>&order,unordered_map<u64,double>&np){
  // needed closure via DFS post-order from targets sorted by pos
  vector<u64> ts; for(u64 t:targets)if(!sset.count(t))ts.push_back(t);
  sort(ts.begin(),ts.end(),[&](u64 a,u64 b){auto fa=posm.find(a),fb=posm.find(b);double pa=fa==posm.end()?1e18:fa->second,pb=fb==posm.end()?1e18:fb->second;return pa<pb||(pa==pb&&a<b);});
  unordered_map<u64,int> st; vector<u64> topo;
  for(u64 r:ts){ if(st[r]==2)continue; vector<pair<u64,int>> stk{{r,0}};
    while(!stk.empty()){auto [v,ph]=stk.back();stk.pop_back();
      if(ph==1){st[v]=2;topo.push_back(v);continue;}
      if(st[v]==2)continue; if(st[v]==1)return false; auto it=d.find(v); if(it==d.end())return false; st[v]=1; stk.push_back({v,1});
      u64 ks[2]={it->second.a,it->second.b}; double pa=0,pb=0;
      auto gp=[&](u64 x){auto f=posm.find(x);return f==posm.end()?0.0:f->second;};
      if(ks[0]!=ks[1]&&gp(ks[0])<gp(ks[1]))swap(ks[0],ks[1]);
      for(int i=0;i<2;i++){u64 x=ks[i];if(i==1&&x==ks[0])continue;if(sset.count(x))continue;if(st[x]==1)return false;if(st[x]==0)stk.push_back({x,0});}
    }}
  unordered_map<u64,vector<u64>> users;
  for(u64 v:topo){auto&f=d.at(v);users[f.a].push_back(v);if(f.b!=f.a)users[f.b].push_back(v);}
  np.clear(); for(u64 v:topo){auto f=posm.find(v);if(f!=posm.end())np[v]=f->second;}
  for(int i=(int)topo.size()-1;i>=0;i--){u64 v=topo[i];if(np.count(v))continue;auto it=users.find(v);double m=1e18;if(it!=users.end())for(u64 u:it->second){auto f=np.find(u);if(f!=np.end())m=min(m,f->second);}np[v]=(m>=1e17)?1e9:m-1e-6;}
  unordered_map<u64,int> indeg; priority_queue<pair<double,u64>,vector<pair<double,u64>>,greater<>> pq;
  for(u64 v:topo){auto&f=d.at(v);int n=0;if(!sset.count(f.a))n++;if(f.b!=f.a&&!sset.count(f.b))n++;indeg[v]=n;if(!n)pq.push({np[v],v});}
  order.clear();
  while(!pq.empty()){auto [p,v]=pq.top();pq.pop();order.push_back(v);auto it=users.find(v);if(it!=users.end())for(u64 u:it->second)if(--indeg[u]==0)pq.push({np[u],u});}
  if(order.size()!=topo.size())return false;
  // width simulate
  unordered_map<u64,int> last; for(size_t i=0;i<order.size();i++){auto&f=d.at(order[i]);last[f.a]=i;last[f.b]=i;}
  int live=0; {unordered_set<u64> sd; for(u64 s:starts)if(last.count(s)&&sd.insert(s).second)live++;}
  for(size_t i=0;i<order.size();i++){u64 v=order[i];auto&f=d.at(v);int fr=0;if(last[f.a]==(int)i&&sset.count(f.a)?true:last[f.a]==(int)i)fr++;
    if(f.b!=f.a&&last[f.b]==(int)i)fr++;
    live-=fr; if(live+1>NREG)return false; if(last.count(v))live++;}
  for(size_t i=0;i<order.size();i++)np[order[i]]=(double)i; // renormalise
  return true;
}
static bool assignDefs(const vector<u64>&X,unordered_map<u64,Def>&out){
  unordered_set<u64> A(starts.begin(),starts.end()); vector<u64> AL(sset.begin(),sset.end());
  vector<u64> un=X; sort(un.begin(),un.end(),[&](u64 a,u64 b){auto fa=posm.find(a),fb=posm.find(b);double pa=fa==posm.end()?1e18:fa->second,pb=fb==posm.end()?1e18:fb->second;return pa<pb;});
  out.clear(); u64 o[8];
  bool prog=true;
  while(!un.empty()&&prog){prog=false;vector<u64> nx;
    for(u64 x:un){auto it=defs.find(x);bool ok=false;
      if(it!=defs.end()&&A.count(it->second.a)&&A.count(it->second.b)){out[x]=it->second;ok=true;}
      else{ for(u64 a:AL){ // x = a + b, a - b, b - a, a*b, a/b, b/a
          u64 b;
          if(x>a&&A.count(b=x-a)){out[x]={'+',a,b};ok=true;break;}
          if(a>x&&A.count(b=a-x)){out[x]={'-',a,b};ok=true;break;}
          if(x+a<=LIM&&A.count(b=x+a)){out[x]={'-',b,a};ok=true;break;}
          if(x%a==0&&A.count(b=x/a)){out[x]={'*',a,b};ok=true;break;}
          if((i128)x*a<=(i128)LIM&&A.count(b=x*a)){out[x]={'/',b,a};ok=true;break;}
          if(a%x==0&&A.count(b=a/x)){out[x]={'/',a,b};ok=true;break;}
        }}
      if(ok){A.insert(x);AL.push_back(x);prog=true;}else nx.push_back(x);}
    un=nx;}
  return un.empty();
}
int main(){
  int ns,nt,nv; u64 seed; double tl; int plateau; 
  scanf("%llu %d",&LIM,&ns); starts.resize(ns); for(auto&s:starts)scanf("%llu",&s); scanf("%d",&nt); targets.resize(nt); for(auto&t:targets)scanf("%llu",&t);
  scanf("%d",&nv); for(int i=0;i<nv;i++){u64 v,a,b;char op;scanf("%llu %c %llu %llu",&v,&op,&a,&b);defs[v]={op,a,b};ord.push_back(v);posm[v]=i;}
  scanf("%llu %lf %d %d",&seed,&tl,&plateau,(int*)&deepOn);
  rng.seed(seed); if(getenv("KMAX"))KMAX=atoi(getenv("KMAX")); for(u64 s:starts)sset.insert(s); for(u64 t:targets)tset.insert(t);
  vector<u64> sd(sset.begin(),sset.end()); starts=sd;
  P1.init(20);INA.init(12); for(u64 s:starts)addv(s); for(u64 v:ord)addv(v);
  auto T0=chrono::steady_clock::now(); auto el=[&]{return chrono::duration<double>(chrono::steady_clock::now()-T0).count();};
  long long tried[3]={0,0,0},eq[3]={0,0,0},lo[3]={0,0,0},acc_s[3]={0,0,0},acc_p[3]={0,0,0},unsched[3]={0,0,0},nok[3]={0,0,0}, tagc[3][4]={}, gainsum[3]={0,0,0};
  long long iters=0; int start_cost=ord.size(); int start_cost0=start_cost; double UPT=getenv("UPT")?atof(getenv("UPT")):3.0; int UPN=getenv("UPN")?atoi(getenv("UPN")):6;
  while(el()<tl){
    iters++; if(P1.used>520000)rebuild();
    int ty=rng()%3; 
    // users
    unordered_map<u64,vector<u64>> users; for(u64 v:ord){auto&f=defs[v];users[f.a].push_back(v);if(f.b!=f.a)users[f.b].push_back(v);}
    unordered_set<u64> D;
    if(ty==0){ u64 h=ord[rng()%ord.size()]; D.insert(h); for(u64 u:users[h])D.insert(u); if(rng()%2) {u64 h2=ord[rng()%ord.size()]; if(users[h2].size()<=3){D.insert(h2);for(u64 u:users[h2])D.insert(u);}} }
    else if(ty==1){ vector<u64> tv; for(u64 v:ord)if(tset.count(v))tv.push_back(v); if(tv.empty())continue;
      auto anc=[&](u64 t){unordered_set<u64> s;vector<u64> st{t};while(!st.empty()){u64 x=st.back();st.pop_back();if(sset.count(x)||!s.insert(x).second)continue;auto&f=defs[x];st.push_back(f.a);st.push_back(f.b);}return s;};
      u64 t1=tv[rng()%tv.size()]; auto a1=anc(t1); vector<pair<int,u64>> ov; for(u64 t:tv)if(t!=t1){auto a2=anc(t);int c=0;for(u64 x:a2)if(a1.count(x))c++;ov.push_back({-c,t});}
      sort(ov.begin(),ov.end()); int extra=1+rng()%3; D.insert(t1); for(int i=0;i<extra&&i<(int)ov.size();i++){int j=rng()%min<int>(ov.size(),6); D.insert(ov[j].second);} 
      bool ch=true; while(ch){ch=false;for(u64 v:ord){if(D.count(v))continue;auto&us=users[v];if(us.empty())continue;bool all=true;for(u64 u:us)if(!D.count(u)){all=false;break;} if(all){D.insert(v);ch=true;}}}
    } else { u64 v=ord[rng()%ord.size()]; D.insert(v); int cap=4+rng()%10; vector<u64> fr{v}; for(int dd=0;dd<2&&(int)D.size()<cap;dd++){vector<u64> nx;for(u64 x:fr)for(u64 u:users[x])if(D.insert(u).second)nx.push_back(u);fr=nx;}
      if(rng()%2){bool ch=true; while(ch){ch=false;for(u64 x:ord){if(D.count(x)||tset.count(x))continue;auto&us=users[x];if(us.empty())continue;bool all=true;for(u64 u:us)if(!D.count(u)){all=false;break;} if(all){D.insert(x);ch=true;}}}} }
    // cascade
    unordered_set<u64> removed=D; vector<u64> Llist;
    for(u64 v:ord){if(D.count(v))continue;auto&f=defs[v];if(removed.count(f.a)||removed.count(f.b)){removed.insert(v);Llist.push_back(v);}}
    { int nt=0; for(u64 x:removed)if(!tset.count(x))nt++; if(nt>KMAX||nt==0)continue; }
    vector<u64> remList(removed.begin(),removed.end()); sort(remList.begin(),remList.end());
    for(u64 x:remList)delv(x);
    // re-add derivable L
    unordered_set<u64> readded; {bool ch=true;while(ch){ch=false;for(u64 x:Llist){if(readded.count(x))continue;if(der(x)){addv(x);readded.insert(x);ch=true;}}}}
    vector<u64> G,remvd; int k=0; for(u64 x:remList){if(readded.count(x))continue;remvd.push_back(x);if(tset.count(x))G.push_back(x);else k++;}
    size_t R=G.size();
    bool done=false; unordered_map<u64,Def> nd; vector<u64> neword; unordered_map<u64,double> np; vector<u64> bestN; bool found=false; int foundB=-1,tag=0;
    if(k>=1){
      tried[ty]++;
      bool up=(plateau==2&&el()<UPT&&(int)ord.size()<start_cost0+UPN); int bmax=min(k+(up?1:0),plateau?4:min(k-1,4)); 
      for(int b=0;b<=bmax&&!found;b++){ nodes=0;nodeLim=b==0?10:(b==1?3000:6000); visited.clear(); vector<u64> N; size_t m=trail.size(); int tg=0;
        sort(G.begin(),G.end()); 
        if(rec(b,G,N,0,tg)){found=true;foundB=b;bestN=N;tag=tg;}
        undoTo(m);
      }
      if(getenv("DBG"))fprintf(stderr,"D k=%d R=%zu found=%d b=%d up=%d\n",k,G.size(),(int)found,foundB,(int)up);
      if(found){ // new solution cost
        if(foundB<k)lo[ty]++; else eq[ty]++;
        // build X
        vector<u64> X; for(u64 v:ord)if(!removed.count(v)||readded.count(v))X.push_back(v); for(u64 g:G)X.push_back(g); for(u64 n:bestN)X.push_back(n);
        sort(X.begin(),X.end()); X.erase(unique(X.begin(),X.end()),X.end());
        if(assignDefs(X,nd)){
          // needed closure
          unordered_map<u64,Def> need; vector<u64> st; for(u64 t:targets)if(!sset.count(t))st.push_back(t); bool bad=false;
          while(!st.empty()){u64 x=st.back();st.pop_back();if(sset.count(x)||need.count(x))continue;auto it=nd.find(x);if(it==nd.end()){bad=true;break;}need[x]=it->second;st.push_back(it->second.a);st.push_back(it->second.b);}
          if(!bad){ int cost=need.size(); bool same=false;
            if(cost==(int)ord.size()){same=true;for(auto&kv:need)if(!defs.count(kv.first)){same=false;break;}}
            if(cost<(int)ord.size()||(cost==(int)ord.size()&&!same&&plateau)||(up&&cost==(int)ord.size()+1)){
              if(schedule(need,neword,np)){ done=true; if(cost<(int)ord.size())acc_s[ty]++;else acc_p[ty]++; gainsum[ty]+= (long)ord.size()-cost; tagc[ty][tag]++;
                defs=need; ord=neword; posm=np; 
                // rebuild avail
                vector<u64> keep; for(u64 s:starts)keep.push_back(s);
                // structure: undo to match: simply rebuild
                AV.clear(); for(u64 s:starts)AV.push_back(s); for(u64 v:ord)AV.push_back(v); rebuild();
                if(cost<start_cost){start_cost=cost; fprintf(stderr,"t=%.1f cost %d (ty %d tag %d)\n",el(),cost,ty,tag);} }
              else unsched[ty]++; } } }
    } }
    if(!done){ // restore structure
      for(u64 x:remList)if(!readded.count(x))addv(x);
    }
  }
  printf("%zu\n",ord.size()); for(u64 v:ord){auto&f=defs[v];printf("%llu %c %llu %llu\n",v,f.op,f.a,f.b);} 
  printf("STATS iters=%lld ",iters); const char*nm[3]={"helper_consumers","joint_targets","dominated_subtree"};
  for(int t=0;t<3;t++)printf("[%s tried=%lld eq=%lld lo=%lld acc_strict=%lld acc_plateau=%lld unsched=%lld gain=%lld tags=%lld/%lld/%lld] ",nm[t],tried[t],eq[t],lo[t],acc_s[t],acc_p[t],unsched[t],gainsum[t],tagc[t][1],tagc[t][2],tagc[t][3]);
  printf("\n"); }
