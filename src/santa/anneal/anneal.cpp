// Local search on the VALUE SET of a program. See anneal_driver.py.
// stdin: ns nt nreg limit seed timelimit_cpu_s T
//        starts / targets / m then m values (non-start values of the initial program)
// argv[1]: output file; written at every new best: lines "v op a b" in a schedulable order.
#include <bits/stdc++.h>
using namespace std;
typedef long long ll; typedef unsigned long long ull; typedef __int128 i128;

static const int MAXS = 448, CAP = 10, HB = 10, HS = 1 << HB;
int NS, NT, NREG; ll LIMIT; double TEMP;
vector<ll> TG;  // sorted targets (non-start)

struct Rng { ull s; ull next(){ s ^= s << 13; s ^= s >> 7; s ^= s << 17; return s; }
  int below(int n){ return (int)(next() % (ull)n); } double uni(){ return (next() >> 11) * (1.0 / 9007199254740992.0); } } rng;

static inline int hfn(ll k){ return (int)(((ull)k * 0x9E3779B97F4A7C15ULL) >> (64 - HB)); }
static inline ull mix(ull x){ x ^= x >> 33; x *= 0xff51afd7ed558ccdULL; x ^= x >> 33; x *= 0xc4ceb9fe1a85ec53ULL; x ^= x >> 33; return x; }

struct Rec { uint8_t op; uint16_t a, b; };  // 0 + ,1 - ,2 * ,3 /

struct State {
  int n, nfree;
  double pos[MAXS]; ll val[MAXS]; bool alive[MAXS], tgt[MAXS]; int nrec[MAXS]; Rec rec[MAXS][CAP]; int freeS[MAXS];
  ll hkey[HS]; int hslot[HS];
  void init(){ n = 0; nfree = 0; memset(alive, 0, sizeof alive); for (int i = 0; i < HS; i++) hslot[i] = -1; }
  int find(ll k) const { int i = hfn(k); while (hslot[i] >= 0){ if (hkey[i] == k) return hslot[i]; i = (i + 1) & (HS - 1);} return -1; }
  void hins(ll k, int s){ int i = hfn(k); while (hslot[i] >= 0) i = (i + 1) & (HS - 1); hkey[i] = k; hslot[i] = s; }
  void herase(ll k){
    int i = hfn(k); while (hkey[i] != k || hslot[i] < 0) i = (i + 1) & (HS - 1);
    int j = i;
    for (;;){ j = (j + 1) & (HS - 1); if (hslot[j] < 0) break; int h = hfn(hkey[j]);
      if ((i <= j) ? (i < h && h <= j) : (i < h || h <= j)) continue;
      hkey[i] = hkey[j]; hslot[i] = hslot[j]; i = j; }
    hslot[i] = -1;
  }
  void addRec(int z, int op, int a, int b){
    if (z < NS) return;
    if (op == 0 || op == 2){ if (a > b) swap(a, b); }
    int c = nrec[z];
    for (int k = 0; k < c; k++) if (rec[z][k].op == op && rec[z][k].a == a && rec[z][k].b == b) return;
    if (c >= CAP) return;
    rec[z][c] = {(uint8_t)op, (uint16_t)a, (uint16_t)b}; nrec[z] = c + 1;
  }
  void pair(int s, int y){
    ll xv = val[s], yv = val[y]; int z;
    ll r = xv + yv; if (r <= LIMIT && (z = find(r)) >= 0 && z != s && z != y) addRec(z, 0, s, y);
    if (xv > yv){ if ((z = find(xv - yv)) >= 0 && z != s && z != y) addRec(z, 1, s, y); }
    else if (yv > xv){ if ((z = find(yv - xv)) >= 0 && z != s && z != y) addRec(z, 1, y, s); }
    i128 m = (i128)xv * yv; if (m <= LIMIT && (z = find((ll)m)) >= 0 && z != s && z != y) addRec(z, 2, s, y);
    if (xv % yv == 0 && (z = find(xv / yv)) >= 0 && z != s && z != y) addRec(z, 3, s, y);
    if (yv % xv == 0 && (z = find(yv / xv)) >= 0 && z != s && z != y) addRec(z, 3, y, s);
  }
  int addValue(ll x, bool isStart){
    int s; if (nfree) s = freeS[--nfree]; else s = n++;
    val[s] = x; pos[s] = -1; alive[s] = true; nrec[s] = 0; tgt[s] = binary_search(TG.begin(), TG.end(), x);
    hins(x, s);
    for (int y = 0; y < n; y++) if (alive[y]) pair(s, y);
    if (!isStart){
      for (int y = 0; y < n; y++) if (alive[y] && y != s){
        ll yv = val[y]; int w;
        if (x > yv && (w = find(x - yv)) >= 0 && w != s) addRec(s, 0, y, w);
        if (x + yv <= LIMIT && (w = find(x + yv)) >= 0 && w != s) addRec(s, 1, w, y);
        if (x % yv == 0 && (w = find(x / yv)) >= 0 && w != s) addRec(s, 2, y, w);
        i128 m = (i128)x * yv; if (m <= LIMIT && (w = find((ll)m)) >= 0 && w != s) addRec(s, 3, w, y);
      }
      // x = x? self pairs handled: a+a via y loop (w==y)
      if (x % 2 == 0){ int w = find(x / 2); if (w >= 0 && w != s) addRec(s, 0, w, w); }
      ll q = (ll)sqrtl((long double)x); for (ll t = max(1LL, q - 1); t <= q + 1; t++) if (t * t == x){ int w = find(t); if (w >= 0 && w != s) addRec(s, 2, w, w); }
    }
    return s;
  }
  void removeSlots(const bool* kill){  // batch
    for (int s = 0; s < n; s++) if (alive[s] && kill[s]){ herase(val[s]); alive[s] = false; nrec[s] = 0; freeS[nfree++] = s; }
    for (int z = NS; z < n; z++) if (alive[z]){ int c = 0;
      for (int k = 0; k < nrec[z]; k++){ Rec r = rec[z][k]; if (alive[r.a] && alive[r.b]) rec[z][c++] = r; }
      nrec[z] = c; }
  }
};

struct An {
  int level[MAXS], q[MAXS], nq; bool reached[MAXS], need[MAXS]; Rec ch[MAXS];
  int pend[MAXS][CAP], head[MAXS], nxt[MAXS * CAP * 2];
  int nN;
};

static void bfs(const State& S, An& A){
  int n = S.n;
  for (int i = 0; i < n; i++){ A.head[i] = -1; A.reached[i] = false; A.need[i] = false; }
  for (int z = NS; z < n; z++) if (S.alive[z]) for (int k = 0; k < S.nrec[z]; k++){
    const Rec& r = S.rec[z][k]; int nd = (z * CAP + k) * 2;
    A.pend[z][k] = (r.a == r.b) ? 1 : 2;
    A.nxt[nd] = A.head[r.a]; A.head[r.a] = nd;
    if (r.b != r.a){ A.nxt[nd + 1] = A.head[r.b]; A.head[r.b] = nd + 1; }
  }
  A.nq = 0;
  for (int i = 0; i < NS; i++){ A.reached[i] = true; A.level[i] = 0; A.q[A.nq++] = i; }
  for (int qi = 0; qi < A.nq; qi++){
    int u = A.q[qi];
    for (int nd = A.head[u]; nd >= 0; nd = A.nxt[nd]){
      int z = (nd >> 1) / CAP, k = (nd >> 1) % CAP;
      if (--A.pend[z][k] == 0 && !A.reached[z]){ A.reached[z] = true; A.level[z] = A.level[u] + 1; A.q[A.nq++] = z; }
    }
  }
}

// returns false if some target is not reached. prefer: slot whose use is rewarded (or -1)
static bool choose(const State& S, An& A, int prefer){
  for (ll t : TG){ int s = S.find(t); if (s < 0 || !A.reached[s]) return false; A.need[s] = true; }
  int nN = 0;
  for (int qi = A.nq - 1; qi >= 0; qi--){
    int v = A.q[qi]; if (v < NS || !A.need[v]) continue;
    nN++;
    int best = 1 << 30, cnt = 0, bk = -1;
    for (int k = 0; k < S.nrec[v]; k++){
      const Rec& r = S.rec[v][k];
      if (A.level[r.a] >= A.level[v] || A.level[r.b] >= A.level[v] || !A.reached[r.a] || !A.reached[r.b]) continue;
      int sc = 4;
      if (r.a >= NS && !A.need[r.a]) sc += 4;
      if (r.b >= NS && r.b != r.a && !A.need[r.b]) sc += 4;
      if (r.a == prefer || r.b == prefer) sc -= 12;
      if (sc < best){ best = sc; bk = k; cnt = 1; } else if (sc == best && rng.below(++cnt) == 0) bk = k;
    }
    if (bk < 0) return false;
    A.ch[v] = S.rec[v][bk];
    A.need[A.ch[v].a] = true; A.need[A.ch[v].b] = true;
  }
  A.nN = nN;
  return true;
}

static ull setHash(const State& S, const An& A){ ull h = 0; for (int s = NS; s < S.n; s++) if (S.alive[s] && A.need[s]) h ^= mix((ull)S.val[s]); return h; }

static void prune(State& S, const An& A){
  static bool kill[MAXS]; for (int s = 0; s < S.n; s++) kill[s] = S.alive[s] && s >= NS && !A.need[s];
  S.removeSlots(kill);
}

// ---------- scheduler (mirrors path_relinking.emit width rule) ----------
static bool schedule(const State& S, const An& A, vector<int>& order, int tries){
  int n = S.n; static int cnt[MAXS], rem0[MAXS], dep0[MAXS], rem[MAXS], dep[MAXS], cons[MAXS][64], ncons[MAXS];
  static int V[MAXS]; int nv = 0;
  for (int s = 0; s < n; s++){ cnt[s] = 0; ncons[s] = 0; }
  for (int s = NS; s < n; s++) if (S.alive[s] && A.need[s]) V[nv++] = s;
  for (int i = 0; i < nv; i++){ int v = V[i]; const Rec& r = A.ch[v]; int nd = 0;
    cnt[r.a]++; if (r.b != r.a) cnt[r.b]++;
    if (r.a >= NS){ nd++; if (ncons[r.a] < 64) cons[r.a][ncons[r.a]++] = v; else return false; }
    if (r.b != r.a && r.b >= NS){ nd++; if (ncons[r.b] < 64) cons[r.b][ncons[r.b]++] = v; else return false; }
    dep0[v] = nd; }
  for (int s = 0; s < n; s++) rem0[s] = cnt[s];
  int live0 = 0; for (int s = 0; s < NS; s++) if (cnt[s] > 0) live0++;
  static int ready[MAXS]; static double ep[MAXS];
  for (int qi = 0; qi < A.nq; qi++){ int v = A.q[qi]; if (v < NS) { ep[v] = -1; continue; }
    if (S.pos[v] >= 0) ep[v] = S.pos[v]; else { const Rec& r = A.ch[v]; ep[v] = max(ep[r.a], ep[r.b]) + 0.5; } }
  for (int t = 0; t < tries; t++){
    for (int s = 0; s < n; s++){ rem[s] = rem0[s]; dep[s] = dep0[s]; }
    int nr = 0; for (int i = 0; i < nv; i++) if (dep0[V[i]] == 0) ready[nr++] = V[i];
    int live = live0; order.clear(); bool ok = true; int noise = t == 0 ? 0 : 1 + (t % 4);
    for (int step = 0; step < nv; step++){
      int bi = -1; double bs = 1e18;
      for (int i = 0; i < nr; i++){ int c = ready[i]; const Rec& r = A.ch[c];
        int freed = (rem[r.a] == 1) + (r.b != r.a && rem[r.b] == 1);
        if (live - freed + 1 > NREG) continue;
        double sc = (t % 3 == 1) ? ep[c] * 8 + (live - freed + (cnt[c] > 0)) * 0.01 + rng.uni() * 0.001 : (live - freed + (cnt[c] > 0)) * 8 + (noise ? rng.below(noise * 3 + 1) : (int)(rng.next() & 1));
        if (sc < bs){ bs = sc; bi = i; } }
      if (bi < 0){ ok = false; break; }
      int c = ready[bi]; ready[bi] = ready[--nr]; const Rec& r = A.ch[c];
      int freed = (rem[r.a] == 1) + (r.b != r.a && rem[r.b] == 1);
      rem[r.a]--; if (r.b != r.a) rem[r.b]--;
      live = live - freed + (cnt[c] > 0); order.push_back(c);
      for (int k = 0; k < ncons[c]; k++) if (--dep[cons[c][k]] == 0) ready[nr++] = cons[c][k];
    }
    if (ok) return true;
  }
  return false;
}

// ---------- repair search ----------
struct PH { ll key; uint32_t stamp; uint32_t pk; };
static const int PB = 17;
struct PairTab {
  PH* t; uint32_t stamp = 0; int count = 0; vector<ll> keys;
  PairTab(){ t = new PH[1 << PB](); }
  inline int fn(ll k) const { return (int)(((ull)k * 0x9E3779B97F4A7C15ULL) >> (64 - PB)); }
  void ins(ll k){
    if (k <= 0 || k > LIMIT || count > (1 << PB) * 6 / 10) return;
    int i = fn(k); while (t[i].stamp == stamp){ if (t[i].key == k) return; i = (i + 1) & ((1 << PB) - 1); }
    t[i].key = k; t[i].stamp = stamp; count++; keys.push_back(k);
  }
  inline bool has(ll k) const { int i = fn(k); while (t[i].stamp == stamp){ if (t[i].key == k) return true; i = (i + 1) & ((1 << PB) - 1); } return false; }
  void build(const State& S, const An* A){
    stamp++; count = 0; keys.clear();
    static int R[MAXS]; int nr = 0; for (int s = 0; s < S.n; s++) if (S.alive[s] && (!A || A->reached[s])) R[nr++] = s;
    for (int i = 0; i < nr; i++) for (int j = i; j < nr; j++){
      ll a = S.val[R[i]], b = S.val[R[j]];
      ins(a + b); if (a > b) ins(a - b); else if (b > a) ins(b - a);
      i128 m = (i128)a * b; if (m <= LIMIT) ins((ll)m);
      if (a % b == 0) ins(a / b); if (b % a == 0) ins(b / a);
    }
  }
};
static PairTab PT, SW;
// x such that m = x (form) a ; -1 if none
static inline ll reqOf(ll m, ll a, int f){
  switch (f){
    case 0: return m > a ? m - a : -1;
    case 1: return (m + a <= LIMIT) ? m + a : -1;
    case 2: return a > m ? a - m : -1;
    case 3: return (m % a == 0) ? m / a : -1;
    case 4: { i128 p = (i128)m * a; return p <= LIMIT ? (ll)p : -1; }
    default: return (a % m == 0) ? a / m : -1;
  }
}

struct Stats { ll moves = 0, noop = 0, invalid = 0, evalOK = 0, accepted = 0, side = 0, down = 0, uphill = 0, widthRej = 0, repairFail = 0, swaps = 0, rebuilds = 0, d1 = 0, d2 = 0, mitm = 0, resets = 0, n1=0,n2=0,n3=0,n4=0; } ST;

// returns false on failure. Mutates S (adds values). A is refreshed by bfs.
static bool repair(State& S, An& A, int budget){
  static int R[MAXS];
  for (int iter = 0; iter < 6; iter++){
    bfs(S, A);
    ll miss[40]; int nm = 0;
    for (ll t : TG){ int s = S.find(t); if (s < 0) s = S.addValue(t, false), bfs(S, A); if (!A.reached[s]) miss[nm++] = t; }
    if (!nm) return true;
    if (budget <= 0) return false;
    ll m = miss[rng.below(nm)];
    int nr = 0; for (int s = 0; s < S.n; s++) if (S.alive[s] && A.reached[s]) R[nr++] = s;
    PT.build(S, &A);
    int off = rng.below(nr), foff = rng.below(6);
    // d1
    for (int ii = 0; ii < nr; ii++){ ll a = S.val[R[(ii + off) % nr]];
      for (int ff = 0; ff < 6; ff++){ int f = (ff + foff) % 6; ll x = reqOf(m, a, f);
        if (x > 0 && x <= LIMIT && S.find(x) < 0 && PT.has(x)){ S.addValue(x, false); budget -= 1; ST.d1++; goto next; } } }
    if (budget >= 2){
      // d2 chain: m = y f a ; y = x g a2
      for (int smp = 0; smp < 60; smp++){ ll a = S.val[R[rng.below(nr)]]; int f = rng.below(6); ll y = reqOf(m, a, f);
        if (y <= 0 || y > LIMIT || S.find(y) >= 0) continue;
        for (int i2 = 0; i2 < nr; i2++){ ll a2 = S.val[R[i2]];
          for (int g = 0; g < 6; g++){ ll x = reqOf(y, a2, g);
            if (x > 0 && x <= LIMIT && x != y && S.find(x) < 0 && PT.has(x)){ S.addValue(x, false); S.addValue(y, false); budget -= 2; ST.d2++; goto next; } } } }
      // mitm: m = x f y with x,y both pair results
      int K = PT.keys.size();
      for (int smp = 0; smp < 3000 && K; smp++){ ll x = PT.keys[rng.below(K)]; if (S.find(x) >= 0) continue;
        int f = rng.below(6); ll y = reqOf(m, x, f);
        if (y > 0 && y <= LIMIT && y != x && S.find(y) < 0 && PT.has(y)){ S.addValue(x, false); S.addValue(y, false); budget -= 2; ST.mitm++; goto next; } }
    }
    return false;
    next:;
  }
  return false;
}

int main(int argc, char** argv){
  ll seed, m; double tl;
  if (scanf("%d %d %d %lld %lld %lf %lf", &NS, &NT, &NREG, &LIMIT, &seed, &tl, &TEMP) != 7) return 1;
  vector<ll> starts(NS), tg(NT);
  for (auto& x : starts) scanf("%lld", &x);
  for (auto& x : tg) scanf("%lld", &x);
  scanf("%lld", &m); vector<ll> init(m); for (auto& x : init) scanf("%lld", &x);
  rng.s = seed * 2654435761ULL + 88172645463325252ULL; for (int i = 0; i < 10; i++) rng.next();
  TG = tg; sort(TG.begin(), TG.end());
  static State cur, trial, best; static An A;
  cur.init();
  for (ll v : starts) cur.addValue(v, true);   // starts distinct assumed (driver dedups)
  { int ip = 0; for (ll v : init){ int sl = cur.addValue(v, false); cur.pos[sl] = ip++; } }
  bfs(cur, A); vector<int> order;
  if (!choose(cur, A, -1)){ fprintf(stderr, "init invalid\n"); return 2; }
  prune(cur, A);
  int curLen; ull curH; vector<int> curOrder; bool okInit = false;
  for (int att = 0; att < 200 && !okInit; att++){
    bfs(cur, A); choose(cur, A, -1); curLen = A.nN; curH = setHash(cur, A);
    okInit = schedule(cur, A, curOrder, 20); }
  if (!okInit){ fprintf(stderr, "init unschedulable\n"); return 3; }
  int bestLen = curLen; best = cur; An Ab = A;
  int origLen = curLen;
  const char* outp = argv[1];
  auto writeBest = [&](const State& S, const An& Aa, const vector<int>& ord){
    string tmp = string(outp) + ".tmp"; FILE* f = fopen(tmp.c_str(), "w");
    for (int s : ord){ const Rec& r = Aa.ch[s]; fprintf(f, "%lld %c %lld %lld\n", S.val[s], "+-*/"[r.op], S.val[r.a], S.val[r.b]); }
    fclose(f); rename(tmp.c_str(), outp); };
  writeBest(cur, A, curOrder);
  timespec t0; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t0);
  auto now = [&](){ timespec t; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t); return (t.tv_sec - t0.tv_sec) + (t.tv_nsec - t0.tv_nsec) * 1e-9; };
  double el = 0; ll lastBestIter = 0, iter = 0; ll stallLimit = 400000;
  An At; bool swDirty = true; Rec savedForce[CAP], savedRec[CAP]; int savedN = 0, forcedV = -1;
  while (true){
    if ((iter & 255) == 0){ el = now(); if (el > tl) break; }
    iter++; ST.moves++;
    memcpy(&trial, &cur, sizeof(State));
    int prefer = -1; bool okMove = false; forcedV = -1;
    // helpers
    static int H[MAXS]; int nh = 0; for (int s = NS; s < trial.n; s++) if (trial.alive[s] && !trial.tgt[s]) H[nh++] = s;
    bool doSwap = rng.below(100) < 55 || nh == 0;
    if (doSwap){
      ST.swaps++;
      if (swDirty){ SW.build(cur, nullptr); swDirty = false; }
      int v; do { v = NS + rng.below(trial.n - NS); } while (!trial.alive[v]);
      ll cand[700]; int nc = 0; ll vv = trial.val[v];
      for (int a = 0; a < trial.n; a++) if (trial.alive[a]) for (int f = 0; f < 6; f++){ ll x = reqOf(vv, trial.val[a], f);
        if (x > 0 && x <= LIMIT && nc < 700 && SW.has(x) && trial.find(x) < 0) cand[nc++] = x; }
      if (!nc){ ST.noop++; ST.n1++; continue; }
      ll x = cand[rng.below(nc)];
      int xs = trial.addValue(x, false);
      if (trial.nrec[xs] == 0){ ST.noop++; ST.n2++; continue; }
      prefer = xs; okMove = true;
      { int c = 0; for (int k = 0; k < trial.nrec[v]; k++){ Rec r = trial.rec[v][k]; if (r.a == xs || r.b == xs) savedForce[c++] = r; }
        if (!c){ ST.noop++; ST.n2++; continue; }
        memcpy(savedRec, trial.rec[v], sizeof savedRec); savedN = trial.nrec[v];
        for (int k = 0; k < c; k++) trial.rec[v][k] = savedForce[k]; trial.nrec[v] = c; forcedV = v; }
      bfs(trial, A);
    } else {
      ST.rebuilds++;
      int r = H[rng.below(nh)];
      static bool kill[MAXS]; memset(kill, 0, sizeof(bool) * trial.n); kill[r] = true;
      if (nh > 3 && rng.below(100) < 30){ int r2 = H[rng.below(nh)]; kill[r2] = true; }
      trial.removeSlots(kill);
      int budget = 1 + rng.below(4);
      okMove = repair(trial, A, budget);
      if (!okMove){ ST.repairFail++; continue; }
      bfs(trial, A);
    }
    bool chosenOK = choose(trial, A, prefer);
    if (forcedV >= 0){ memcpy(trial.rec[forcedV], savedRec, sizeof savedRec); trial.nrec[forcedV] = savedN; }
    if (!chosenOK){ ST.invalid++; continue; }
    int newLen = A.nN; ull h = setHash(trial, A);
    if (h == curH){ ST.noop++; (doSwap?ST.n3:ST.n4)++; continue; }
    ST.evalOK++;
    int d = newLen - curLen;
    bool acc = d <= 0 || (d <= 2 && rng.uni() < exp(-d / TEMP));
    if (!acc) continue;
    prune(trial, A);
    // after prune A's need[] indexes still valid (slots unchanged)
    if (!schedule(trial, A, order, 6)){ ST.widthRej++; continue; }
    ST.accepted++; if (d == 0) ST.side++; else if (d < 0) ST.down++; else ST.uphill++;
    memcpy(&cur, &trial, sizeof(State)); swDirty = true; curLen = newLen; curH = h; curOrder = order;
    if (curLen < bestLen){ bestLen = curLen; best = cur; Ab = A; writeBest(cur, A, curOrder); lastBestIter = iter;
      fprintf(stderr, "best %d at %.1fs iter %lld\n", bestLen, now(), iter); }
    // note: A.ch refers to slots of cur; keep Ab copy for best
    if (iter - lastBestIter > stallLimit){
      memcpy(&cur, &best, sizeof(State)); bfs(cur, A); choose(cur, A, -1); curLen = A.nN; curH = setHash(cur, A); swDirty = true;
      schedule(cur, A, curOrder, 40); lastBestIter = iter; ST.resets++; }
  }
  double cpu = now();
  printf("{\"orig\":%d,\"best\":%d,\"cpu\":%.1f,\"moves\":%lld,\"moves_per_s\":%.0f,\"swaps\":%lld,\"rebuilds\":%lld,\"noop\":%lld,\"repair_fail\":%lld,\"invalid\":%lld,\"eval_ok\":%lld,\"accepted\":%lld,\"side\":%lld,\"down\":%lld,\"uphill\":%lld,\"width_rej\":%lld,\"d1\":%lld,\"d2\":%lld,\"mitm\":%lld,\"resets\":%lld,\"n1\":%lld,\"n2\":%lld,\"n3\":%lld,\"n4\":%lld}\n",
    origLen, bestLen, cpu, ST.moves, ST.moves / max(cpu, 1e-9), ST.swaps, ST.rebuilds, ST.noop, ST.repairFail, ST.invalid, ST.evalOK, ST.accepted, ST.side, ST.down, ST.uphill, ST.widthRej, ST.d1, ST.d2, ST.mitm, ST.resets,ST.n1,ST.n2,ST.n3,ST.n4);
  return 0;
}
