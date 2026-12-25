// Fit a value set into R registers, allowing values to be dropped and recomputed later (each recomputation is one extra write).
// fit48 PUZZLES SETS THREADS SECS [R=48] [seed]     PUZZLES: id limit k starts.. t targets..    SETS: id v1 v2 ..   (one line per set)
// Output: id setsize writes | op ra rb rd ...       Search: annealing over order and derivations; phase 1 on register overflow, phase 2 on the simulated number of writes.
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <map>
#include <mutex>
#include <sstream>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>
using namespace std; typedef unsigned long long u64; typedef unsigned __int128 u128;
struct Puz { string id; u64 L; vector<u64> st, tg; };
struct Der { int a, b; char op; };
struct Fit {
    const Puz& P; int R, k, N, n; vector<u64> val; vector<vector<Der>> O; vector<char> isT; u64 rs; bool ok = true;
    vector<int> seq, ch, pos; vector<vector<int>> uses;
    double pT0 = 2, pT1 = 0.2, pS0 = 1, pS1 = 0.08, pF = 0.05, pB = 0.5; void par() { auto g = [](const char* n, double& v) { if (getenv(n)) v = atof(getenv(n)); }; g("T0", pT0); g("T1", pT1); g("S0", pS0); g("S1", pS1); g("FR", pF); g("PB", pB); }
    double u() { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return (rs >> 11) * 0x1.0p-53; } int rnd(int m) { return (int)(u() * m); }
    Fit(const Puz& p, const vector<u64>& S, int R_, u64 seed) : P(p), R(R_), rs(seed * 0x9E3779B97F4A7C15ull | 1) {
        unordered_map<u64, int> ix; for (u64 v : p.st) if (!ix.count(v)) { ix[v] = val.size(); val.push_back(v); } k = val.size(); for (u64 v : S) if (!ix.count(v)) { ix[v] = val.size(); val.push_back(v); } N = val.size(); n = N - k; O.resize(N); isT.assign(N, 0);
        for (u64 t : p.tg) { if (!ix.count(t)) { ok = false; return; } isT[ix[t]] = 1; }
        auto add = [&](u128 r, int a, int b, char op) { if (r == 0 || r > p.L) return; auto it = ix.find((u64)r); if (it == ix.end() || it->second == a || it->second == b) return; O[it->second].push_back({a, b, op}); };
        for (int a = 0; a < N; a++) for (int b = 0; b < N; b++) { u64 x = val[a], y = val[b]; if (a <= b) { add((u128)x + y, a, b, '+'); add((u128)x * y, a, b, '*'); } if (x > y) { add(x - y, a, b, '-'); if (x % y == 0) add(x / y, a, b, '/'); } else if (a == b) add(1, a, b, '/'); }
        uses.resize(N); last.assign(N, -1); }
    // ---- start: random ready derivations, then finish the target whose unfinished part changes the live count least
    bool init(double noise) {
        ch.assign(N, -1); vector<char> done(N, 0); for (int i = 0; i < k; i++) done[i] = 1; vector<int> todo; for (int i = k; i < N; i++) todo.push_back(i);
        while (!todo.empty()) { size_t sz = todo.size(); for (size_t i = sz; i > 1; i--) swap(todo[i - 1], todo[rnd(i)]); vector<int> nx; for (int x : todo) { int c = 0, pick = -1; for (int j = 0; j < (int)O[x].size(); j++) if (done[O[x][j].a] && done[O[x][j].b] && rnd(++c) == 0) pick = j; if (pick < 0) nx.push_back(x); else { ch[x] = pick; done[x] = 1; } } if (nx.size() == sz) return false; todo = nx; }
        vector<int> rem(N, 0), sinks; for (int x = k; x < N; x++) { auto& d = O[x][ch[x]]; rem[d.a]++; if (d.b != d.a) rem[d.b]++; } for (int x = k; x < N; x++) if (isT[x] || !rem[x]) sinks.push_back(x);
        fill(done.begin() + k, done.end(), 0); seq.clear(); vector<int> mk(N, 0), dec(N, 0), cone, stk; int ms = 0;
        while (!sinks.empty()) { double bs = 1e18; int bi = -1; for (int i = 0; i < (int)sinks.size(); i++) { int t = sinks[i]; if (done[t]) { sinks[i--] = sinks.back(); sinks.pop_back(); continue; }
                cone.clear(); stk.assign(1, t); mk[t] = ++ms; while (!stk.empty()) { int x = stk.back(); stk.pop_back(); cone.push_back(x); auto& d = O[x][ch[x]]; for (int y : {d.a, d.b}) if (!done[y] && mk[y] != ms) { mk[y] = ms; stk.push_back(y); } }
                vector<int> tc; for (int x : cone) { auto& d = O[x][ch[x]]; if (!dec[d.a]++) tc.push_back(d.a); if (d.b != d.a && !dec[d.b]++) tc.push_back(d.b); } int net = 0; for (int y : tc) if (done[y] && rem[y] == dec[y]) net--; for (int x : cone) if (rem[x] > dec[x]) net++; for (int y : tc) dec[y] = 0;
                double s = net + 0.02 * cone.size() + noise * u(); if (s < bs) bs = s, bi = i; }
            if (bi < 0) break; emit(sinks[bi], done, rem); }
        pos.assign(N, -1); for (int i = 0; i < n; i++) pos[seq[i]] = i; return (int)seq.size() == n; }
    bool given(double noise) {      // the order of the input file, moved later only where operands are missing; derivation = the one whose operands are used last
        ch.assign(N, -1); vector<char> done(N, 0); for (int i = 0; i < k; i++) done[i] = 1; vector<pair<double, int>> o; for (int i = k; i < N; i++) o.push_back({i + noise * u(), i}); sort(o.begin(), o.end()); seq.clear(); vector<int> rem(N, 0), lu(N, -1);
        while (!o.empty()) { vector<pair<double, int>> nx; for (auto& q : o) { int x = q.second, pick = -1, c = 0; double bs = -1; for (int j = 0; j < (int)O[x].size(); j++) { auto& d = O[x][j]; if (!done[d.a] || !done[d.b]) continue; double sc = min(lu[d.a], lu[d.b]) + 5 * u(); if (sc > bs) bs = sc, pick = j; } (void)c; if (pick < 0) { nx.push_back(q); continue; } ch[x] = pick; done[x] = 1; lu[x] = lu[O[x][pick].a] = lu[O[x][pick].b] = seq.size(); seq.push_back(x); } if (nx.size() == o.size()) return false; o = nx; }
        pos.assign(N, -1); for (int i = 0; i < n; i++) pos[seq[i]] = i; return true; }
    void emit(int x, vector<char>& done, vector<int>& rem) { if (done[x]) return; auto d = O[x][ch[x]]; if (rnd(2)) swap(d.a, d.b); emit(d.a, done, rem); emit(d.b, done, rem); done[x] = 1; seq.push_back(x); rem[d.a]--; if (d.a != d.b) rem[d.b]--; }
    // ---- energies
    vector<int> last; int from = 0; double e0 = 0;
    double over() { fill(last.begin(), last.end(), -1); for (int i = 0; i < n; i++) { auto& d = O[seq[i]][ch[seq[i]]]; last[d.a] = i; last[d.b] = i; } int a = 0; for (int i = 0; i < k; i++) a += last[i] >= 0; double e = 0;
        for (int i = 0; i < n; i++) { int x = seq[i]; auto& d = O[x][ch[x]]; a -= last[d.a] == i; if (d.b != d.a) a -= last[d.b] == i; int o = a + 1 - R; e += o > 0 ? o : o == 0 ? 0.1 : 0; a += last[x] > i; } return e; }
    struct Op { char op; int a, b, d; }; vector<Op> out; vector<int> rg, held, nuP, fr; int W, cnt; bool em = false; double vn = 0;
    inline int nu(int v) const { return nuP[v] < (int)uses[v].size() ? uses[v][nuP[v]] : 1 << 20; }
    bool room(const int* pr, int np) {      // free one register if none is free: drop the value that is cheapest to bring back, latest next use first
        if (!fr.empty()) return true; int bv = -1; double bs = -1e18; for (int r = 0; r < R; r++) { int v = held[r]; bool pc = false; for (int i = 0; i < np; i++) pc |= pr[i] == v; if (pc) continue; int nv = nu(v); double c = 3;
            for (auto& d : O[v]) if (rg[d.a] >= 0 && rg[d.b] >= 0) { int m = min(nu(d.a), nu(d.b)); if (m >= nv && m < 1 << 20) { c = 1; break; } c = min(c, 1.6); }
            double s = (nv >= 1 << 20 ? 1e6 : log(nv - now + 1.0)) - 1.5 * c + (vn > 0 ? vn * u() : 0); if (s > bs) bs = s, bv = v; }
        if (bv < 0) return false; int r = rg[bv]; rg[bv] = -1; held[r] = -1; fr.push_back(r); return true; }
    int now = 0;
    bool put(int v, int a, int b, char op) { int r = fr.back(); if (em) out.push_back({op, rg[a], rg[b], r}); fr.pop_back(); rg[v] = r; held[r] = v; W++; return true; }
    bool bring(int v, int dep, int* pr, int np) {      // recompute a dropped value
        if (rg[v] >= 0) return true; if (v < 0 || np > 16) return false; int bj = -1, bs = 1 << 30; for (int j = 0; j < (int)O[v].size(); j++) { auto& d = O[v][j]; if (rg[d.a] >= 0 && rg[d.b] >= 0) { bj = j; bs = 0; break; } }
        if (bj < 0) { if (dep <= 0) return false; for (int j = 0; j < (int)O[v].size(); j++) { auto& d = O[v][j]; int m = (rg[d.a] < 0) + (rg[d.b] < 0), s = m; for (int y : {d.a, d.b}) if (rg[y] < 0) { if (y >= k && (pos[y] < 0 || pos[y] >= now)) s += 1000; bool e = false; for (auto& f : O[y]) if (rg[f.a] >= 0 && rg[f.b] >= 0) { e = true; break; } if (!e) s += 3; for (int i = 0; i < np; i++) if (pr[i] == y) s += 1000; } if (s < bs) bs = s, bj = j; } if (bj < 0 || bs >= 1000) return false; }
        auto d = O[v][bj]; pr[np] = d.a; pr[np + 1] = d.b; pr[np + 2] = v; if (rg[d.a] < 0 && !bring(d.a, dep - 1, pr, np + 3)) return false; if (rg[d.b] < 0 && !bring(d.b, dep - 1, pr, np + 3)) return false; if (rg[d.a] < 0) return false;
        if (!room(pr, np + 2)) return false; if (rg[d.a] < 0 || rg[d.b] < 0) return false; put(v, d.a, d.b, d.op);
        for (int y : {d.a, d.b}) if (rg[y] >= 0 && nuP[y] >= (int)uses[y].size()) { int r = rg[y]; rg[y] = -1; held[r] = -1; fr.push_back(r); } return true; }
    double sim() {
        for (auto& q : uses) q.clear(); for (int i = 0; i < n; i++) { auto& d = O[seq[i]][ch[seq[i]]]; uses[d.a].push_back(i); if (d.b != d.a) uses[d.b].push_back(i); } rg.assign(N, -1); held.assign(R, -1); nuP.assign(N, 0); fr.clear(); W = 0; out.clear();
        int used = P.st.size(); for (int i = 0; i < k; i++) if (!uses[i].empty()) { int r = 0; while (P.st[r] != val[i]) r++; rg[i] = r; held[r] = i; } for (int r = R - 1; r >= 0; r--) if (held[r] < 0) fr.push_back(r); (void)used;
        for (int p = 0; p < n; p++) { int x = seq[p]; now = p; auto d = O[x][ch[x]]; int pr[24] = {d.a, d.b}; 
            if (rg[d.a] < 0 || rg[d.b] < 0) { if (!bring(d.a, 5, pr, 2) || !bring(d.b, 5, pr, 2) || rg[d.a] < 0) return 1e6 - p; }
            int ra = rg[d.a], rb = rg[d.b]; nuP[d.a]++; if (d.b != d.a) nuP[d.b]++;
            for (int y : {d.a, d.b}) if (rg[y] >= 0 && nuP[y] >= (int)uses[y].size()) { int r = rg[y]; rg[y] = -1; held[r] = -1; fr.push_back(r); }
            if (fr.empty()) { int no = -1; if (!room(&no, 0)) return 1e6 - p; }
            int r = fr.back(); if (em) out.push_back({d.op, ra, rb, r}); W++; if (!uses[x].empty()) { fr.pop_back(); rg[x] = r; held[r] = x; } }
        return W - n; }
    // ---- annealing over one energy
    template <class F> double anneal(F f, double T0, double T1, double secs, double stop, vector<int>& bq, vector<int>& bc) {
        auto t0 = chrono::steady_clock::now(); double cur = f(), best = cur, T = T0; bq = seq; bc = ch; vector<vector<int>> us(N); auto bu = [&] { for (auto& q : us) q.clear(); for (int x = k; x < N; x++) { auto& d = O[x][ch[x]]; us[d.a].push_back(x); if (d.b != d.a) us[d.b].push_back(x); } }; bu();
        for (long it = 0;; it++) { if (it % 128 == 0) { double fr = chrono::duration<double>(chrono::steady_clock::now() - t0).count() / secs; if (fr >= 1 || best <= stop) break; T = T0 * pow(T1 / T0, fr); }
            int i = rnd(n), x = seq[i]; if (rnd(6) == 0) { if (O[x].size() < 2) continue; int j = rnd(O[x].size()), oj = ch[x]; auto& d = O[x][j]; if (j == oj || pos[d.a] >= i || pos[d.b] >= i) continue; ch[x] = j; double e = f(); if (e <= cur || u() < exp((cur - e) / T)) { cur = e; bu(); if (e < best) best = e, bq = seq, bc = ch; } else ch[x] = oj; continue; }
            if (pB > 0 && u() < pB) { vector<int> bl{x}; for (size_t h = 0; h < bl.size() && bl.size() < 12; h++) { auto& d = O[bl[h]][ch[bl[h]]]; for (int y : {d.a, d.b}) if (y >= k && us[y].size() == 1 && find(bl.begin(), bl.end(), y) == bl.end()) bl.push_back(y); }
                if (bl.size() < 2) continue; vector<int> old = seq, ps(bl.size()); auto in = [&](int y) { return find(bl.begin(), bl.end(), y) != bl.end(); }; int lo = 0, hi = n; for (int y : bl) { auto& d = O[y][ch[y]]; for (int z : {d.a, d.b}) if (!in(z)) lo = max(lo, pos[z] + 1); } for (int y : us[x]) hi = min(hi, pos[y]); if (hi <= lo) continue;
                sort(bl.begin(), bl.end(), [&](int a, int b) { return pos[a] < pos[b]; }); int at = lo + rnd(hi - lo + 1); vector<int> ns; ns.reserve(n); for (int p = 0; p <= n; p++) { if (p == at) for (int y : bl) ns.push_back(y); if (p < n && !in(seq[p])) ns.push_back(seq[p]); } seq = ns; for (int p = 0; p < n; p++) pos[seq[p]] = p; double e = f();
                if (e <= cur || u() < exp((cur - e) / T)) { cur = e; if (e < best) best = e, bq = seq, bc = ch; } else { seq = old; for (int p = 0; p < n; p++) pos[seq[p]] = p; } continue; }
            auto& d = O[x][ch[x]]; int lo = max(pos[d.a], pos[d.b]) + 1, hi = n - 1; for (int y : us[x]) hi = min(hi, pos[y] - 1); if (hi <= lo) continue; int j = rnd(3) ? i + (rnd(2) ? 1 : -1) * (1 + rnd(14)) : lo + rnd(hi - lo + 1); j = max(lo, min(hi, j)); if (j == i) continue;
            auto rot = [&](int a, int b) { if (a < b) rotate(seq.begin() + a, seq.begin() + a + 1, seq.begin() + b + 1); else rotate(seq.begin() + b, seq.begin() + a, seq.begin() + a + 1); for (int p = min(a, b); p <= max(a, b); p++) pos[seq[p]] = p; }; rot(i, j); double e = f();
            if (e <= cur || u() < exp((cur - e) / T)) { cur = e; if (e < best) best = e, bq = seq, bc = ch; } else rot(j, i); }
        seq = bq; ch = bc; for (int i = 0; i < n; i++) pos[seq[i]] = i; return best; }
    bool run(double secs, vector<Op>& prog, double& ov) {
        par(); if (!ok) return false; vector<int> q, c, bq, bc; double be = 1e18; for (int g = 0; g < 60; g++) { if (!(g % 3 == 2 ? given(g < 4 ? 0 : 6 * u()) : init(g ? 2.5 * u() : 0))) return false; double e = over(); if (e < be) be = e, bq = seq, bc = ch, from = g; } seq = bq; ch = bc; e0 = be; for (int i = 0; i < n; i++) pos[seq[i]] = i;
        ov = anneal([&] { return over(); }, pT0, pT1, secs * pF, 0, q, c); auto mix = [&] { double s = sim(); return s + 0.03 * over(); }; anneal(mix, pS0, pS1, secs * (1 - pF), 0.99, q, c);
        em = true; double b = 1e18; vector<Op> bo; for (int t = 0; t < 400; t++) { vn = t ? 1.5 * u() : 0; double s = sim(); if (s < b) b = s, bo = out; } em = false; vn = 0; prog = bo; return b < 1e5; }
};
int main(int argc, char** argv) {
    map<string, Puz> P; { ifstream f(argv[1]); string l; while (getline(f, l)) { istringstream s(l); Puz p; int a; s >> p.id >> p.L >> a; p.st.resize(a); for (auto& v : p.st) s >> v; s >> a; p.tg.resize(a); for (auto& v : p.tg) s >> v; P[p.id] = p; } }
    vector<pair<string, vector<u64>>> J; { ifstream f(argv[2]); string l; while (getline(f, l)) { istringstream s(l); string id; s >> id; vector<u64> v; u64 x; while (s >> x) v.push_back(x); if (P.count(id)) J.push_back({id, v}); } }
    int T = atoi(argv[3]); double secs = atof(argv[4]); int R = argc > 5 ? atoi(argv[5]) : 48; u64 seed = argc > 6 ? atoll(argv[6]) : 1; atomic<int> nx(0); mutex mu; vector<thread> th;
    for (int t = 0; t < T; t++) th.emplace_back([&] { for (int j; (j = nx++) < (int)J.size();) { Fit f(P[J[j].first], J[j].second, R, seed * 1000 + j); vector<Fit::Op> pr; double ov = -1; bool g = f.run(secs, pr, ov); lock_guard<mutex> l(mu); fprintf(stderr, "%s set %d overflow %.1f writes %zu | first %.1f kind %d\n", J[j].first.c_str(), f.n, ov, g ? pr.size() : 0, f.e0, f.from % 3);
            if (!g) continue; printf("%s %d %zu |", J[j].first.c_str(), f.n, pr.size()); for (auto& o : pr) printf(" %c %d %d %d", o.op, o.a, o.b, o.d); puts(""); fflush(stdout); } });
    for (auto& t : th) t.join();
}
