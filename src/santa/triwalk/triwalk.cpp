// triwalk: value-set local search over TRIPLE CLOSURES (own implementation).
// Idea source: public Kaggle dataset "DAG LNS programs" by goodpjw2008 (Apache 2.0), engine "triwalk".
// Built only from the written description in our brief; no code from that dataset is used.
//
// State: set V of values (starts + computed). A triple is a+b=c or a*b=c with all three in V; any two derive the third.
// V is valid iff the closure of the starts under the triples of V covers V. Cost = |V| - |starts|.
// stdin: ns nt nreg limit seed cpu_seconds T debug
//        starts / targets / m then m values (non-start values of the initial program, in program order)
// argv[1]: output file, lines "v op a b" in a schedulable order, written at every new best.
#include <bits/stdc++.h>
using namespace std;
typedef long long ll; typedef unsigned long long ull; typedef __int128 i128;

static const int MAXS = 640, HB = 11, HS = 1 << HB, PB = 20, PM = (1 << PB) - 1;
static double REBSHARE = 0.3; static int REBMASK = 3; static int NS, NT, NREG; static ll LIMIT; static double TEMP; static int DEBUG;
static vector<ll> TG; static unordered_map<ll,double> POSOF;
struct Rng { ull s; ull next(){ s ^= s << 13; s ^= s >> 7; s ^= s << 17; return s; }
  int below(int n){ return (int)(next() % (ull)n); } double uni(){ return (next() >> 11) * (1.0 / 9007199254740992.0); } } rng;
static inline int hfn(ll k){ return (int)(((ull)k * 0x9E3779B97F4A7C15ULL) >> (64 - HB)); }
static inline int pfn(ll k){ return (int)(((ull)k * 0x9E3779B97F4A7C15ULL) >> (64 - PB)); }

struct Tr { int a, b, c; uint8_t type; bool alive; };      // type 0: a+b=c ; 1: a*b=c  (a may equal b)
struct PEnt { ll key; int cnt; int cidx; };                 // cnt = real + (unary<<16); cnt==0 means empty
static const int UN = 1 << 16;

// derive slot s from the other two members of t. op: 0 + 1 - 2 * 3 / ; value(s) = o1 op o2
static inline bool roleOps(const Tr& t, int s, int& o1, int& o2, int& op){
  if (s == t.c){ o1 = t.a; o2 = t.b; op = t.type ? 2 : 0; }
  else { if (t.a == t.b) return false; if (s == t.a){ o1 = t.c; o2 = t.b; } else { o1 = t.c; o2 = t.a; } op = t.type ? 3 : 1; }
  return o1 != s && o2 != s;      // degenerate triple y*1=y never derives y from itself
}

struct State {
  int n = 0; vector<int> freeS;
  ll val[MAXS]; bool alive[MAXS], tgt[MAXS]; double pos[MAXS]; int sup[MAXS];
  vector<int> trip[MAXS], kids[MAXS];
  vector<Tr> TR; vector<int> freeT;
  ll hk[HS]; int hs[HS];
  vector<PEnt> PT; vector<ll> cand; int nonstart = 0; int tent = -1;
  State(){ PT.assign(1 << PB, PEnt{0, 0, -1}); for (int i = 0; i < HS; i++) hs[i] = -1; memset(alive, 0, sizeof alive); }
  // ---- V hash
  int find(ll k) const { int i = hfn(k); while (hs[i] >= 0){ if (hk[i] == k) return hs[i]; i = (i + 1) & (HS - 1);} return -1; }
  void hins(ll k, int s){ int i = hfn(k); while (hs[i] >= 0) i = (i + 1) & (HS - 1); hk[i] = k; hs[i] = s; }
  void herase(ll k){
    int i = hfn(k); while (hs[i] < 0 || hk[i] != k) i = (i + 1) & (HS - 1);
    int j = i;
    for (;;){ j = (j + 1) & (HS - 1); if (hs[j] < 0) break; int h = hfn(hk[j]);
      if ((i <= j) ? (i < h && h <= j) : (i < h || h <= j)) continue;
      hk[i] = hk[j]; hs[i] = hs[j]; i = j; }
    hs[i] = -1;
  }
  // ---- pair table
  int pfind(ll r) const { int i = pfn(r); while (PT[i].cnt && PT[i].key != r) i = (i + 1) & PM; return PT[i].cnt ? i : -1; }
  void perase(int i){
    int j = i;
    for (;;){ j = (j + 1) & PM; if (!PT[j].cnt) break; int h = pfn(PT[j].key);
      if ((i <= j) ? (i < h && h <= j) : (i < h || h <= j)) continue;
      PT[i] = PT[j]; i = j; }
    PT[i].cnt = 0;
  }
  void candRemove(int pos){
    ll last = cand.back(); cand.pop_back();
    if (pos < (int)cand.size()){ cand[pos] = last; int i = pfind(last); PT[i].cidx = pos; }
  }
  void candFix(int i){
    int real = PT[i].cnt & (UN - 1), un = PT[i].cnt >> 16;
    bool should = real >= 1 && real + un >= 2 && find(PT[i].key) < 0;
    if (should && PT[i].cidx < 0){ PT[i].cidx = cand.size(); cand.push_back(PT[i].key); }
    else if (!should && PT[i].cidx >= 0){ int p = PT[i].cidx; PT[i].cidx = -1; candRemove(p); }
  }
  void touch(ll r, int d){
    if (r <= 0 || r > LIMIT) return;
    int i = pfn(r); while (PT[i].cnt && PT[i].key != r) i = (i + 1) & PM;
    if (!PT[i].cnt){ PT[i].key = r; PT[i].cidx = -1; }
    PT[i].cnt += d;
    if (PT[i].cnt == 0){ if (PT[i].cidx >= 0){ int p = PT[i].cidx; PT[i].cidx = -1; candRemove(p); i = pfind(r); } perase(i); return; }
    candFix(i);
  }
  void reeval(ll r){ int i = pfind(r); if (i >= 0) candFix(i); }
  void pairUpdate(int s, int d){   // add (d=+1) or remove (d=-1) all relations involving slot s with every alive slot (incl. itself)
    ll x = val[s];
    for (int y = 0; y < n; y++) if (alive[y] && y != s){
      ll yv = val[y], lo = min(x, yv), hi = max(x, yv);
      touch(x + yv, d);
      if (hi - lo != lo) touch(hi - lo, d);
      if (lo > 1){ i128 m = (i128)x * yv; if (m <= LIMIT) touch((ll)m, d);
        if (hi % lo == 0 && hi / lo != lo) touch(hi / lo, d); }
    }
    touch(x + x, d); if (x > 1) touch(1, d);
    if (x > 1){ i128 m = (i128)x * x; if (m <= LIMIT) touch((ll)m, d); }
    if (x % 2 == 0) touch(x / 2, d * UN);
    if (x > 1){ ll q = (ll)sqrtl((long double)x); for (ll t = max(2LL, q - 1); t <= q + 1; t++) if (t * t == x) touch(t, d * UN); }
  }
  // ---- triples
  void addTriple(int a, int b, int c, int type){
    int id; if (!freeT.empty()){ id = freeT.back(); freeT.pop_back(); } else { id = TR.size(); TR.push_back({}); }
    TR[id] = {a, b, c, (uint8_t)type, true};
    trip[a].push_back(id); if (b != a) trip[b].push_back(id); if (c != a && c != b) trip[c].push_back(id);
  }
  static void vrem(vector<int>& v, int id){ for (size_t i = 0; i < v.size(); i++) if (v[i] == id){ v[i] = v.back(); v.pop_back(); return; } }
  void delTriple(int id){ Tr& t = TR[id]; vrem(trip[t.a], id); if (t.b != t.a) vrem(trip[t.b], id); if (t.c != t.a && t.c != t.b) vrem(trip[t.c], id); t.alive = false; freeT.push_back(id); }
  void addTriplesFor(int w){
    ll wv = val[w];
    for (int y = 0; y < n; y++) if (alive[y] && y != w){
      ll yv = val[y]; int p; ll r;
      if (wv == 1) addTriple(y, w, y, 1);          // value 1 = y / y (degenerate triple y*1=y; only derives the 1)
      else if (yv == 1) addTriple(w, y, w, 1);
      r = wv + yv; if (r <= LIMIT && (p = find(r)) >= 0) addTriple(w, y, p, 0);                      // A
      if (wv > yv){ r = wv - yv; p = find(r); if (p >= 0 && yv <= r) addTriple(y, p, w, 0); }        // B (p==y allowed)
      if (yv == 2 * wv) addTriple(w, w, y, 0);                                                          // C special
      if (wv > 1 && yv > 1){ i128 m = (i128)wv * yv; if (m <= LIMIT && (p = find((ll)m)) >= 0) addTriple(w, y, p, 1); }  // D
      if (yv > 1 && wv % yv == 0){ r = wv / yv; p = find(r); if (p >= 0 && yv <= r) addTriple(y, p, w, 1); }            // E
      if (wv > 1 && yv % wv == 0 && yv / wv == wv) addTriple(w, w, y, 1);                               // F special
    }
  }
  // ---- supports
  void unsup(int s){
    if (sup[s] < 0) return; int o1, o2, op; roleOps(TR[sup[s]], s, o1, o2, op);
    if (o1 >= NS) vrem(kids[o1], s); if (o2 != o1 && o2 >= NS) vrem(kids[o2], s); sup[s] = -1;
  }
  void setSup(int s, int tid){
    unsup(s); int o1, o2, op; roleOps(TR[tid], s, o1, o2, op); sup[s] = tid;
    if (o1 >= NS) kids[o1].push_back(s); if (o2 != o1 && o2 >= NS) kids[o2].push_back(s);
  }
  // ---- slots
  int allocSlot(ll v){
    int s; if (!freeS.empty()){ s = freeS.back(); freeS.pop_back(); } else s = n++;
    val[s] = v; alive[s] = true; sup[s] = -1; pos[s] = -1; trip[s].clear(); kids[s].clear();
    tgt[s] = binary_search(TG.begin(), TG.end(), v); hins(v, s); return s;
  }
  int addStart(ll v){ int s = allocSlot(v); addTriplesFor(s); pairUpdate(s, 1); reeval(v); return s; }
  int addTent(ll v){ int s = allocSlot(v); addTriplesFor(s); nonstart++; tent = s; return s; }   // no pair table yet
  void finalizeAdd(){ int s = tent; tent = -1; pairUpdate(s, 1); reeval(val[s]); }
  void undoTent(){
    int s = tent; tent = -1; unsup(s);
    while (!trip[s].empty()) delTriple(trip[s].back());
    herase(val[s]); alive[s] = false; freeS.push_back(s); nonstart--;
  }
  void removeSlot(int s){   // s alive, no dependents, committed in pair table
    pairUpdate(s, -1); unsup(s);
    while (!trip[s].empty()) delTriple(trip[s].back());
    herase(val[s]); alive[s] = false; freeS.push_back(s); nonstart--; reeval(val[s]);
  }
  bool buildSupports(vector<int>* rank = nullptr){   // BFS closure; returns true iff all alive slots reached
    static int q[MAXS]; static bool av[MAXS]; int nq = 0;
    for (int s = 0; s < n; s++) av[s] = false;
    for (int s = 0; s < NS; s++){ av[s] = true; q[nq++] = s; sup[s] = -1; }
    for (int s = NS; s < n; s++) if (alive[s]){ kids[s].clear(); sup[s] = -1; }
    for (int qi = 0; qi < nq; qi++){ int s = q[qi];
      for (int tid : trip[s]){ const Tr& t = TR[tid]; int ms[3] = {t.a, t.b, t.c};
        for (int k = 0; k < 3; k++){ int m = ms[k]; if (av[m]) continue; int o1, o2, op;
          if (roleOps(t, m, o1, o2, op) && av[o1] && av[o2]){ av[m] = true; sup[m] = tid; q[nq++] = m; } } } }
    int cnt = 0; for (int s = 0; s < n; s++) if (alive[s]) cnt++;
    if (rank){ rank->assign(n, 1 << 30); for (int i = 0; i < nq; i++) (*rank)[q[i]] = i; }
    if (nq != cnt) return false;
    for (int s = NS; s < n; s++) if (alive[s]){ int tid = sup[s]; sup[s] = -1; setSup(s, tid); }
    return true;
  }
  int cost() const { return nonstart; }
  // prune leaves (non-start non-target without dependents)
  int pruneLeaves(){
    int removed = 0; bool ch = true;
    while (ch){ ch = false;
      for (int s = NS; s < n; s++) if (alive[s] && !tgt[s] && kids[s].empty()){ removeSlot(s); removed++; ch = true; } }
    return removed;
  }
  // ---- removal test
  int lostSt[MAXS], regSt[MAXS], stampc = 0, newSup[MAXS]; int Lbuf[MAXS];
  bool tryRemove(int u){
    if (u < NS || tgt[u] || !alive[u]) return false;
    if (kids[u].empty()){ if (tent >= 0) finalizeAdd(); removeSlot(u); pruneLeaves(); return true; }
    // cheap filter: every direct dependent needs a triple not containing u
    for (int c : kids[u]){ bool ok = false; for (int tid : trip[c]){ const Tr& t = TR[tid]; if (t.a != u && t.b != u && t.c != u){ int o1, o2, op; if (roleOps(t, c, o1, o2, op)){ ok = true; break; } } } if (!ok) return false; }
    int st = ++stampc; int nl = 0; Lbuf[nl++] = u; lostSt[u] = st;
    for (int i = 0; i < nl; i++) for (int c : kids[Lbuf[i]]) if (lostSt[c] != st){ lostSt[c] = st; Lbuf[nl++] = c; }
    int remaining = nl - 1; bool prog = true;
    while (remaining > 0 && prog){ prog = false;
      for (int i = 1; i < nl; i++){ int x = Lbuf[i]; if (regSt[x] == st) continue;
        for (int tid : trip[x]){ int o1, o2, op; if (!roleOps(TR[tid], x, o1, o2, op)) continue;
          bool a1 = lostSt[o1] != st || regSt[o1] == st, a2 = lostSt[o2] != st || regSt[o2] == st;
          if (a1 && a2){ newSup[x] = tid; regSt[x] = st; remaining--; prog = true; break; } } } }
    if (remaining > 0) return false;
    if (tent >= 0) finalizeAdd();
    for (int i = 1; i < nl; i++) setSup(Lbuf[i], newSup[Lbuf[i]]);
    removeSlot(u); pruneLeaves(); return true;
  }
};

static void checkState(struct State& S);
// ---------------- scheduler ----------------
struct Rec { int op, a, b; };
static bool scheduleState(State& S, vector<int>& order, Rec* RC, int tries){
  int n = S.n; static int cnt[MAXS], rem0[MAXS], dep0[MAXS], rem[MAXS], dep[MAXS], cons[MAXS][64], ncons[MAXS], V[MAXS];
  static double ep[MAXS]; vector<int> rank; if (!S.buildSupports(&rank)){ fprintf(stderr, "schedule: state not closed\n"); if (DEBUG) checkState(S); return false; }
  int nv = 0; for (int s = NS; s < n; s++) if (S.alive[s]) V[nv++] = s;
  for (int t = 0; t < tries; t++){
    // recipes: t==0 current supports, else random acyclic (rank) choice
    for (int s = 0; s < n; s++){ cnt[s] = 0; ncons[s] = 0; }
    for (int i = 0; i < nv; i++){ int v = V[i]; int o1, o2, op;
      if (t == 0){ roleOps(S.TR[S.sup[v]], v, o1, o2, op); }
      else { int pick = -1, c = 0; for (int tid : S.trip[v]){ int a, b, p; if (!roleOps(S.TR[tid], v, a, b, p)) continue; if (rank[a] >= rank[v] || rank[b] >= rank[v]) continue; if (rng.below(++c) == 0){ pick = tid; } }
        roleOps(S.TR[pick], v, o1, o2, op); }
      RC[v] = {op, o1, o2}; int nd = 0;
      cnt[o1]++; if (o2 != o1) cnt[o2]++;
      if (o1 >= NS){ nd++; if (ncons[o1] < 64) cons[o1][ncons[o1]++] = v; else return false; }
      if (o2 != o1 && o2 >= NS){ nd++; if (ncons[o2] < 64) cons[o2][ncons[o2]++] = v; else return false; }
      dep0[v] = nd; }
    for (int s = 0; s < n; s++) rem0[s] = cnt[s];
    int live0 = 0; for (int s = 0; s < NS; s++) if (cnt[s] > 0) live0++;
    vector<int> ord2 = vector<int>(V, V + nv); sort(ord2.begin(), ord2.end(), [&](int x, int y){ return rank[x] < rank[y]; });
    for (int s = 0; s < NS; s++) ep[s] = -1;
    for (int v : ord2){ if (S.pos[v] >= 0) ep[v] = S.pos[v]; else ep[v] = max(ep[RC[v].a], ep[RC[v].b]) + 0.5; }
    for (int sub = 0; sub < 3; sub++){
      for (int s = 0; s < n; s++){ rem[s] = rem0[s]; dep[s] = dep0[s]; }
      static int ready[MAXS]; int nr = 0; for (int i = 0; i < nv; i++) if (dep0[V[i]] == 0) ready[nr++] = V[i];
      int live = live0; order.clear(); bool ok = true; int noise = (t + sub) == 0 ? 0 : 1 + ((t + sub) % 4);
      for (int step = 0; step < nv; step++){
        int bi = -1; double bs = 1e18;
        for (int i = 0; i < nr; i++){ int c = ready[i]; const Rec& r = RC[c];
          int freed = (rem[r.a] == 1) + (r.b != r.a && rem[r.b] == 1);
          if (live - freed + 1 > NREG) continue;
          double sc = (sub == 1) ? ep[c] * 8 + (live - freed + (cnt[c] > 0)) * 0.01 + rng.uni() * 0.001
                                 : (live - freed + (cnt[c] > 0)) * 8 + (noise ? rng.below(noise * 3 + 1) : (int)(rng.next() & 1));
          if (sc < bs){ bs = sc; bi = i; } }
        if (bi < 0){ ok = false; break; }
        int c = ready[bi]; ready[bi] = ready[--nr]; const Rec& r = RC[c];
        int freed = (rem[r.a] == 1) + (r.b != r.a && rem[r.b] == 1);
        rem[r.a]--; if (r.b != r.a) rem[r.b]--;
        live = live - freed + (cnt[c] > 0); order.push_back(c);
        for (int k = 0; k < ncons[c]; k++) if (--dep[cons[c][k]] == 0) ready[nr++] = cons[c][k];
      }
      if (ok) return true;
    }
  }
  return false;
}

// ---------------- debug checker ----------------
static void fail(const char* m){ fprintf(stderr, "CHECK FAILED: %s\n", m); abort(); }
static void checkState(State& S){
  State* F = new State();
  for (int s = 0; s < NS; s++) F->addStart(S.val[s]);
  vector<ll> vs; for (int s = NS; s < S.n; s++) if (S.alive[s]) vs.push_back(S.val[s]);
  for (ll v : vs){ int s = F->allocSlot(v); F->addTriplesFor(s); F->nonstart++; F->pairUpdate(s, 1); F->reeval(v); }
  auto trset = [&](State& X){ set<array<ll,4>> r; multiset<array<ll,4>> m; for (auto& t : X.TR) if (t.alive){ ll a = X.val[t.a], b = X.val[t.b]; if (a > b) swap(a, b); m.insert({t.type, a, b, X.val[t.c]}); } return m; };
  if (trset(S) != trset(*F)) fail("triples differ");
  for (int s = 0; s < S.n; s++) if (S.alive[s]){ if (S.find(S.val[s]) != s) fail("vhash");
    for (int tid : S.trip[s]){ const Tr& t = S.TR[tid]; if (!t.alive || (t.a != s && t.b != s && t.c != s)) fail("incidence"); } }
  map<ll,int> m1, m2; for (auto& e : S.PT) if (e.cnt) m1[e.key] = e.cnt; for (auto& e : F->PT) if (e.cnt) m2[e.key] = e.cnt;
  if (m1 != m2){ for (auto& kv : m1) if (!m2.count(kv.first) || m2[kv.first] != kv.second) fprintf(stderr, "pt diff key %lld S=%d F=%d\n", kv.first, kv.second, m2.count(kv.first) ? m2[kv.first] : -1);
    fail("pair counts differ"); }
  set<ll> c1(S.cand.begin(), S.cand.end()), c2(F->cand.begin(), F->cand.end());
  if (c1 != c2 || c1.size() != S.cand.size()) fail("cand differ");
  for (size_t i = 0; i < S.cand.size(); i++){ int e = S.pfind(S.cand[i]); if (e < 0 || S.PT[e].cidx != (int)i) fail("cidx"); }
  // supports: valid, acyclic, kids consistent
  static int col[MAXS]; for (int s = 0; s < S.n; s++) col[s] = 0;
  function<void(int)> dfs = [&](int s){ if (s < NS || col[s] == 2) return; if (col[s] == 1) fail("support cycle"); col[s] = 1;
    if (S.sup[s] < 0 || !S.TR[S.sup[s]].alive) fail("no support"); int o1, o2, op; if (!roleOps(S.TR[S.sup[s]], s, o1, o2, op)) fail("bad role");
    if (!S.alive[o1] || !S.alive[o2]) fail("dead operand"); dfs(o1); dfs(o2); col[s] = 2; };
  for (int s = NS; s < S.n; s++) if (S.alive[s]) dfs(s);
  for (int s = NS; s < S.n; s++) if (S.alive[s]){ for (int c : S.kids[s]){ if (!S.alive[c]) fail("dead kid"); int o1, o2, op; roleOps(S.TR[S.sup[c]], c, o1, o2, op); if (o1 != s && o2 != s) fail("kid not using"); }
    int o1, o2, op; roleOps(S.TR[S.sup[s]], s, o1, o2, op);
    for (int o : {o1, o2}) if (o >= NS){ if (find(S.kids[o].begin(), S.kids[o].end(), s) == S.kids[o].end()) fail("kid missing"); } }
  int cnt = 0; for (int s = NS; s < S.n; s++) if (S.alive[s]) cnt++; if (cnt != S.nonstart) fail("nonstart count");
  for (ll t : TG) if (S.find(t) < 0) fail("target missing");
  delete F;
}


// ---------------- rebuild move ----------------
// x = y op z solved for y; f: 0: y=x-z  1: y=x+z  2: y=z-x  3: y=x/z  4: y=x*z  5: y=z/x
static inline ll reqOf(ll x, ll z, int f){
  switch (f){
    case 0: return x > z ? x - z : -1;
    case 1: return (x + z <= LIMIT) ? x + z : -1;
    case 2: return z > x ? z - x : -1;
    case 3: return (x % z == 0) ? x / z : -1;
    case 4: { i128 p = (i128)x * z; return p <= LIMIT ? (ll)p : -1; }
    default: return (z % x == 0) ? z / x : -1;
  }
}
struct RebStats { ll tries = 0, nofree = 0, found0 = 0, found1 = 0, found2 = 0, fail = 0, gain = 0, equal = 0; } RS;
static void readd(State& S, ll v){ int s = S.allocSlot(v); S.addTriplesFor(s); S.nonstart++; S.pairUpdate(s, 1); S.reeval(v); auto it = POSOF.find(v); S.pos[s] = it == POSOF.end() ? -1 : it->second; }
// returns cost gain (>=0) if a new structure was applied, -1 if the state was restored
static int rebuildMove(State& S){
  static int xs[MAXS]; int nx = 0; for (int s = NS; s < S.n; s++) if (S.alive[s]) xs[nx++] = s;
  if (nx < 3) return -1;
  RS.tries++;
  int x = -1;
  for (int tr = 0; tr < 30 && x < 0; tr++){ int c = xs[rng.below(nx)]; int o1, o2, op; roleOps(S.TR[S.sup[c]], c, o1, o2, op);
    if ((o1 >= NS && !S.tgt[o1] && S.kids[o1].size() == 1) || (o2 >= NS && !S.tgt[o2] && S.kids[o2].size() == 1)) x = c; }
  if (x < 0) return -1;
  ll xv = S.val[x]; bool wasTgt = S.tgt[x]; int cost0 = S.cost();
  static bool inD[MAXS]; for (int s = 0; s < S.n; s++) inD[s] = false;
  { static int q[MAXS]; int nq = 0; q[nq++] = x; inD[x] = true; for (int i = 0; i < nq; i++) for (int c : S.kids[q[i]]) if (!inD[c]){ inD[c] = true; q[nq++] = c; } }
  S.unsup(x); S.tgt[x] = true;
  vector<ll> R; bool ch = true;
  while (ch){ ch = false; for (int s = NS; s < S.n; s++) if (S.alive[s] && !S.tgt[s] && S.kids[s].empty()){ R.push_back(S.val[s]); S.removeSlot(s); ch = true; } }
  int f = R.size();
  auto restore = [&](){ for (ll v : R) readd(S, v); S.tgt[x] = wasTgt; if (!S.buildSupports()){ fprintf(stderr, "restore failed\n"); abort(); } };
  if (f == 0){ RS.nofree++; restore(); return -1; }
  static int B[MAXS]; static bool inB[MAXS]; int nb = 0;
  for (int s = 0; s < S.n; s++){ inB[s] = false; if (S.alive[s] && !inD[s]){ inB[s] = true; B[nb++] = s; } }
  // y (not in V) is one operation away from two members of B
  auto derivable = [&](ll y){
    for (int i = 0; i < nb; i++){ ll p = S.val[B[i]]; int q;
      if (y > p && (q = S.find(y - p)) >= 0 && inB[q]) return true;                                  // y = p + q
      if (p > y && (q = S.find(p - y)) >= 0 && inB[q]) return true;                                  // y = p - q
      if (p > 1 && y % p == 0 && y / p > 1 && (q = S.find(y / p)) >= 0 && inB[q]) return true;       // y = p * q
      if (p > 1 && y > 1){ i128 m = (i128)y * p; if (m <= LIMIT && (q = S.find((ll)m)) >= 0 && inB[q]) return true; }   // y = q / p
    }
    return false; };
  auto inR = [&](ll y){ for (ll r : R) if (r == y) return true; return false; };
  auto ptok = [&](ll y){ int e = S.pfind(y); return e >= 0 && (S.PT[e].cnt & (UN - 1)) >= 1; };
  vector<ll> news; bool found = false;
  for (int tid : S.trip[x]){ int o1, o2, op; if (!roleOps(S.TR[tid], x, o1, o2, op)) continue; if (inB[o1] && inB[o2]){ found = true; RS.found0++; break; } }
  if (!found){
    int off = rng.below(nb), foff = rng.below(6);
    for (int ii = 0; ii < nb && !found; ii++){ ll z = S.val[B[(ii + off) % nb]];
      for (int ff = 0; ff < 6; ff++){ int fo = (ff + foff) % 6; ll y = reqOf(xv, z, fo);
        if (y <= 0 || y > LIMIT || y == xv || S.find(y) >= 0 || inR(y) || !ptok(y)) continue;
        if (derivable(y)){ news.push_back(y); found = true; RS.found1++; break; } } }
    if (!found && xv % 2 == 0){ ll h = xv / 2; if (S.find(h) < 0 && !inR(h) && ptok(h) && derivable(h)){ news.push_back(h); found = true; RS.found1++; } }
  }
  if (!found && f >= 2){
    static ll Y1[6 * MAXS]; int ny = 0;
    for (int i = 0; i < nb; i++){ ll z = S.val[B[i]]; for (int fo = 0; fo < 6; fo++){ ll y = reqOf(xv, z, fo); if (y > 0 && y <= LIMIT && y != xv && S.find(y) < 0 && ny < 6 * MAXS) Y1[ny++] = y; } }
    for (int smp = 0; smp < 400 && ny && !found; smp++){ ll y1 = Y1[rng.below(ny)]; ll z2 = S.val[B[rng.below(nb)]]; ll y2 = reqOf(y1, z2, rng.below(6));
      if (y2 <= 0 || y2 > LIMIT || y2 == y1 || y2 == xv || S.find(y2) >= 0 || (inR(y2) && inR(y1)) || !ptok(y2)) continue;
      if (derivable(y2)){ news.push_back(y2); news.push_back(y1); found = true; RS.found2++; } }
    for (int smp = 0; smp < 2500 && !found; smp++){ int i = rng.next() & PM; if (!S.PT[i].cnt || (S.PT[i].cnt & (UN - 1)) < 1) continue; ll y1 = S.PT[i].key; if (S.find(y1) >= 0 || y1 == xv) continue;
      for (int fo = 0; fo < 6; fo++){ ll y2 = reqOf(xv, y1, fo); if (y2 <= 0 || y2 > LIMIT || y2 == y1 || S.find(y2) >= 0 || !ptok(y2)) continue;
        if (derivable(y1) && derivable(y2)){ news.push_back(y1); news.push_back(y2); found = true; RS.found2++; break; } } }
  }
  if (!found){ RS.fail++; restore(); return -1; }
  for (ll v : news) readd(S, v);
  S.tgt[x] = wasTgt;
  if (!S.buildSupports()){ fprintf(stderr, "rebuild: buildSupports failed after adding\n"); abort(); }
  S.pruneLeaves();
  int gain = cost0 - S.cost();
  if (gain > 0) RS.gain++; else RS.equal++;
  return gain < 0 ? 0 : gain;
}

struct Stats { ll props = 0, noop = 0, swaps = 0, down = 0, uphill = 0, uphillTry = 0, nremOK = 0, schedFail = 0, resets = 0, bests = 0, filt = 0; } ST;

int main(int argc, char** argv){
  ll seed, m; double tl;
  if (scanf("%d %d %d %lld %lld %lf %lf %d", &NS, &NT, &NREG, &LIMIT, &seed, &tl, &TEMP, &DEBUG) != 8) return 1;
  vector<ll> starts(NS), tg(NT);
  for (auto& x : starts) scanf("%lld", &x);
  for (auto& x : tg) scanf("%lld", &x);
  scanf("%lld", &m); vector<ll> init(m); for (auto& x : init) scanf("%lld", &x);
  rng.s = seed * 2654435761ULL + 88172645463325252ULL; for (int i = 0; i < 10; i++) rng.next();
  TG = tg; sort(TG.begin(), TG.end());
  unordered_map<ll,double>& posOf = POSOF; for (int i = 0; i < (int)init.size(); i++) posOf[init[i]] = i;
  auto loadValues = [&](State& S, const vector<ll>& vals){
    for (ll v : starts) S.addStart(v);
    for (ll v : vals){ int s = S.allocSlot(v); S.addTriplesFor(s); S.nonstart++; S.pairUpdate(s, 1); S.reeval(v); auto it = posOf.find(v); S.pos[s] = it == posOf.end() ? -1 : it->second; }
    if (!S.buildSupports()) return false;
    S.pruneLeaves(); return true; };
  auto valuesOf = [&](State& S){ vector<ll> r; for (int s = NS; s < S.n; s++) if (S.alive[s]) r.push_back(S.val[s]); return r; };
  State* cur = new State();
  if (!loadValues(*cur, init)){ fprintf(stderr, "init invalid\n"); return 2; }
  for (ll t : TG) if (cur->find(t) < 0){ fprintf(stderr, "init misses target\n"); return 2; }
  int origLen = m, bestLen = cur->cost(); vector<ll> bestVals = valuesOf(*cur);
  const char* outp = argv[1]; if (argc > 2) REBSHARE = atof(argv[2]); static Rec RC[MAXS]; vector<int> order;
  auto writeBest = [&](State& S, const vector<int>& ord){
    string tmp = string(outp) + ".tmp"; FILE* f = fopen(tmp.c_str(), "w");
    for (int s : ord){ const Rec& r = RC[s]; fprintf(f, "%lld %c %lld %lld\n", S.val[s], "+-*/"[r.op], S.val[r.a], S.val[r.b]); }
    fclose(f); rename(tmp.c_str(), outp); };
  bool haveOut = false;
  { bool ok = false; for (int att = 0; att < 20 && !ok; att++) ok = scheduleState(*cur, order, RC, 30);
    if (ok){ writeBest(*cur, order); haveOut = true; } else { fprintf(stderr, "init unschedulable (continuing, no output yet)\n"); bestLen = 1 << 30; } }
  timespec t0; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t0);
  auto now = [&](){ timespec t; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t); return (t.tv_sec - t0.tv_sec) + (t.tv_nsec - t0.tv_nsec) * 1e-9; };
  double lastReset = 0, rebTime = 0; ll iter = 0; double expUp = exp(-1.0 / TEMP);
  vector<int> U; static int Ust[MAXS]; int ust = 0;
  while (true){
    if ((iter & 127) == 0){ double el = now(); if (el > tl) break;
      if (el - lastReset > 5.0){ delete cur; cur = new State(); loadValues(*cur, bestVals); lastReset = el; ST.resets++; } }
    iter++; State& S = *cur;
    if (DEBUG && iter % DEBUG == 0) checkState(S);
    if (REBSHARE > 0 && (iter & REBMASK) == 0 && rebTime < REBSHARE * now()){
      double tb = now(); int g = rebuildMove(S); rebTime += now() - tb;
      if (g >= 0 && S.cost() < bestLen){
        bool ok = scheduleState(S, order, RC, 25);
        if (ok){ bestLen = S.cost(); bestVals = valuesOf(S); writeBest(S, order); lastReset = now(); ST.bests++; fprintf(stderr, "best %d at %.1fs iter %lld (rebuild)\n", bestLen, now(), iter); }
        else ST.schedFail++; }
      continue; }
    if (S.cand.empty()) { ST.noop++; continue; }
    ST.props++;
    ll w = S.cand[rng.below(S.cand.size())];
    if (S.find(w) >= 0){ ST.noop++; continue; }
    int cost0 = S.cost();
    int ws = S.addTent(w);
    // choose derivation of w
    { int pick = -1, c = 0; for (int tid : S.trip[ws]){ int a, b, p; if (!roleOps(S.TR[tid], ws, a, b, p)) continue; if (rng.below(++c) == 0) pick = tid; }
      if (pick < 0 || S.trip[ws].size() < 2){ S.undoTent(); ST.noop++; continue; }
      S.setSup(ws, pick); }
    // candidate removals: members of w's triples and the operands of their supports
    U.clear(); ust++;
    auto addU = [&](int x){ if (x >= NS && x != ws && !S.tgt[x] && Ust[x] != ust){ Ust[x] = ust; U.push_back(x); } };
    for (int tid : S.trip[ws]){ const Tr& t = S.TR[tid]; int ms[3] = {t.a, t.b, t.c};
      for (int q : ms){ if (q == ws) continue; addU(q);
        if (q >= NS && S.sup[q] >= 0){ int o1, o2, op; roleOps(S.TR[S.sup[q]], q, o1, o2, op); addU(o1); addU(o2); } } }
    for (size_t i = U.size(); i > 1; i--) swap(U[i - 1], U[rng.below(i)]);
    bool any = false;
    for (int u : U){ if (!S.alive[u]) continue; if (S.tryRemove(u)) any = true; }
    if (any){
      int d = S.cost() - cost0;
      if (S.tent >= 0) S.finalizeAdd();    // (not reached: tryRemove finalizes)
      if (d == 0) ST.swaps++; else ST.down++;
      if (S.cost() < bestLen){
        bool ok = scheduleState(S, order, RC, 25);
        if (ok){ bestLen = S.cost(); bestVals = valuesOf(S); writeBest(S, order); lastReset = now(); ST.bests++;
          fprintf(stderr, "best %d at %.1fs iter %lld\n", bestLen, now(), iter); }
        else ST.schedFail++;
      }
    } else {
      ST.uphillTry++;
      if (S.cost() <= bestLen + 2 && rng.uni() < expUp){
        S.finalizeAdd(); ST.uphill++;
        // sweep: anything removable now?
        vector<int> all; for (int s = NS; s < S.n; s++) if (S.alive[s] && !S.tgt[s]) all.push_back(s);
        for (size_t i = all.size(); i > 1; i--) swap(all[i - 1], all[rng.below(i)]);
        for (int u : all) if (S.alive[u]) S.tryRemove(u);
        if (S.cost() < bestLen){ bool ok = scheduleState(S, order, RC, 25);
          if (ok){ bestLen = S.cost(); bestVals = valuesOf(S); writeBest(S, order); lastReset = now(); ST.bests++; fprintf(stderr, "best %d at %.1fs iter %lld (sweep)\n", bestLen, now(), iter); } else ST.schedFail++; }
      } else S.undoTent();
    }
  }
  if (DEBUG) checkState(*cur);
  double cpu = now();
  printf("{\"orig\":%d,\"best\":%d,\"cpu\":%.1f,\"props\":%lld,\"props_per_s\":%.0f,\"noop\":%lld,\"swaps\":%lld,\"swaps_per_s\":%.0f,\"down\":%lld,\"uphill_try\":%lld,\"uphill\":%lld,\"sched_fail\":%lld,\"resets\":%lld,\"bests\":%lld,\"have_out\":%d,\"reb\":{\"tries\":%lld,\"nofree\":%lld,\"f0\":%lld,\"f1\":%lld,\"f2\":%lld,\"fail\":%lld,\"gain\":%lld,\"equal\":%lld,\"time\":%.1f}}\n",
    origLen, bestLen, cpu, ST.props, ST.props / max(cpu, 1e-9), ST.noop, ST.swaps, ST.swaps / max(cpu, 1e-9), ST.down, ST.uphillTry, ST.uphill, ST.schedFail, ST.resets, ST.bests, (int)haveOut, RS.tries, RS.nofree, RS.found0, RS.found1, RS.found2, RS.fail, RS.gain, RS.equal, rebTime);
  return 0;
}
