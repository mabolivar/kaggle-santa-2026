// DAgger builder: constructs a value set target by target with a wide action space and a learned final choice. Our own code.
// dagb build   PUZ IDS WEIGHTS THREADS [noise seed reps]          -> lines: id seed length | op a b v ; ...
// dagb collect PUZ IDS WEIGHTS THREADS statesPerPuzzle topA seed H -> labels: one line per candidate (state id, cost, features)
// Registers are ignored here; programs are fitted to 48 registers afterwards.
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <memory>
#include <mutex>
#include <sstream>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>
using namespace std; typedef uint64_t u64; typedef unsigned __int128 u128;
static inline double fl2(double d) {   // log2 for d >= 1, error < 1e-3
    uint64_t b; memcpy(&b, &d, 8); int e = int(b >> 52) - 1023; b = (b & 0xFFFFFFFFFFFFFull) | 0x3FF0000000000000ull; double m; memcpy(&m, &b, 8);
    return e + (-2.5056146619801 + m * (4.0496168925862 + m * (-2.0994022811884 + m * (0.6355111165204 + m * -0.0800108769068)))); }
static inline double lg(u64 x) { return log2((double)x + 1.0); }
static inline u64 mix(u64 x) { x *= 0x9E3779B97F4A7C15ull; return x ^ (x >> 29); }
struct HSet {                       // open addressing, 0 = empty
    vector<u64> t; u64 mask = 0; size_t n = 0;
    void init(int bits) { t.assign(size_t(1) << bits, 0); mask = t.size() - 1; n = 0; }
    bool has(u64 v) const { for (u64 i = mix(v) & mask;; i = (i + 1) & mask) { if (t[i] == v) return true; if (!t[i]) return false; } }
    bool add(u64 v) { if (n * 2 > t.size()) grow(); for (u64 i = mix(v) & mask;; i = (i + 1) & mask) { if (t[i] == v) return false; if (!t[i]) { t[i] = v; n++; return true; } } }
    void grow() { vector<u64> o; o.swap(t); t.assign(o.size() * 2, 0); mask = t.size() - 1; n = 0; for (u64 v : o) if (v) add(v); }
};
struct Puz { string id; vector<u64> st, tg; u64 L; unordered_map<u64, float> hint; };   // hint: bonus for building this value (HINTS file)
struct Rec { char op; u64 a, b; };
enum Fam { ADD, SUBX, SUBA, MUL, DIV, MULR, MULS, NEAR, PADD, PMUL, DBL, INC, NFAM };
struct Cand { double base; char op; u64 a, x; u64 y; char op2; int fam; int nops; double sc; };   // n = (a op x) op2 y ; y=0: none ; a,x,y may need building
static const int NF = NFAM + 14, NX = 14;   // NX: features about the remaining targets (key "x" in the weights file)
struct Weights {
    double h[7] = {3.1766856742724006, 2.680483390522748, -0.08334879410289421, 1.7246724972754144, -1.5202436452353532, -0.7259701629945955, 2.819972291233329};
    vector<double> w = vector<double>(NF, 0.0), x;  int beam = 3, budget = 120, topT = 5, wide = 1, topC = 24;
    void load(const string& p) { ifstream f(p); string k; while (f >> k) { if (k == "h") for (double& v : h) f >> v; else if (k == "w") for (double& v : w) f >> v; else if (k == "x") { x.assign(NX, 0); for (double& v : x) f >> v; } else if (k == "beam") f >> beam; else if (k == "budget") f >> budget; else if (k == "topT") f >> topT; else if (k == "wide") f >> wide; else if (k == "topC") f >> topC; else { fprintf(stderr, "bad key %s\n", k.c_str()); exit(2); } } }
};
struct Item { u64 v; bool set; Rec r; };
struct State { vector<u64> S; HSet inS, inP; vector<u64> SP; vector<u64> pend; vector<u64> rem; vector<Item> stk; vector<pair<u64, Rec>> prog; };
struct Builder {
    const Puz& P; const Weights& W; State s; double lbase = 1, logS = 0; u64 rs;
    double noise = 0; bool err = false; long nodes = 0; int picks = 0, maxPicks = -1;   // maxPicks: stop before starting this many new targets
    vector<u64> mk; vector<float> mv; vector<uint32_t> mg; vector<Cand> mc; unordered_map<u64, Cand> plan;   // plan: best known construction of open values, so re-planning never loses it
    uint32_t gen = 1; int bud = 0;
    Builder(const Builder& o) = default;
    Builder(const Puz& p, const Weights& w, u64 seed) : P(p), W(w), rs(seed * 7919 + 12345) {
        s.inS.init(10); s.inP.init(13); mk.assign(1 << 14, 0); mv.assign(1 << 14, 0); mg.assign(1 << 14, 0); mc.resize(1 << 14);
        for (u64 v : p.st) if (!s.inS.has(v)) addVal(v, Rec{'s', 0, 0}, false);
        for (u64 t : p.tg) if (!s.inS.has(t)) s.rem.push_back(t);
        sort(s.rem.begin(), s.rem.end()); s.rem.erase(unique(s.rem.begin(), s.rem.end()), s.rem.end());
    }
    double rnd() { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return (rs >> 11) * (1.0 / 9007199254740992.0); }
    void refresh() { lbase = log2((double)max<u64>(3, s.S.back())); logS = log2((double)s.S.size()); ilb = 1 / lbase; gen++; }
    void pin(u64 v) { if (v && v <= P.L && !s.inS.has(v) && s.inP.add(v)) s.pend.push_back(v); }
    void addVal(u64 v, Rec r, bool out = true) {
        s.inS.add(v); s.S.insert(lower_bound(s.S.begin(), s.S.end(), v), v);
        for (u64 a : s.S) { u64 lo = min(a, v), hi = max(a, v); pin(lo + hi); if (hi > lo) pin(hi - lo); if ((u128)lo * hi <= P.L) pin(lo * hi); if (hi % lo == 0) pin(hi / lo); }
        if (out) s.prog.push_back({v, r});
        auto it = lower_bound(s.rem.begin(), s.rem.end(), v); if (it != s.rem.end() && *it == v) s.rem.erase(it);
        refresh();
    }
    void sortSP() { if (s.pend.empty()) return; sort(s.pend.begin(), s.pend.end()); size_t m = s.SP.size(); s.SP.insert(s.SP.end(), s.pend.begin(), s.pend.end()); inplace_merge(s.SP.begin(), s.SP.begin() + m, s.SP.end()); s.pend.clear(); }
    bool has(u64 v) const { return s.inS.has(v); }
    double bon(u64 v) const { if (P.hint.empty()) return 0; auto it = P.hint.find(v); return it == P.hint.end() ? 0 : it->second; }
    double adj(u64 v, double c) const { return P.hint.empty() || c <= 0 ? c : max(0.1, c - bon(v)); }
    int cls(u64 v) const { return has(v) ? 0 : s.inP.has(v) ? 1 : 2; }
    void feats(u64 m, double& rel, double& nr, double& dv, bool full) const {
        double lm = lg(m); rel = lm / lbase; auto it = lower_bound(s.S.begin(), s.S.end(), m); size_t k = it - s.S.begin();
        u64 d = m; if (k < s.S.size()) d = min(d, s.S[k] - m); if (k) d = min(d, m - s.S[k - 1]);
        nr = lg(d) / max(1.0, lm); dv = 0; if (full) for (size_t j = k, c = 0; j-- > 0 && c < 48; c++) if (s.S[j] >= 2 && m % s.S[j] == 0) { dv = log2((double)s.S[j]) / lm; break; }
    }
    double hx(double rel, double nr, double dv) const { const double* h = W.h; return max(2.0, h[0] + h[1] * rel + h[2] * rel * rel + h[3] * nr + h[4] * dv + h[5] * logS + h[6] * lbase / 64.0); }
    double hq(u64 m, bool full) const { int c = cls(m); if (c < 2) return adj(m, c); double r, n, d; feats(m, r, n, d, full); return adj(m, hx(r, n, d)); }
    double cbase(const Cand& c, bool full) const { double b = c.nops + hq(c.a, full); if (c.x != c.a) b += hq(c.x, full); if (c.y && c.y != c.x && c.y != c.a) b += hq(c.y, full); return b; }
    double thr = 1e18; vector<double> hp; size_t hcap = 48;      // hp: max-heap of the best bases seen for this value
    double ilb = 1;
    void push(vector<Cand>& C, char op, u64 a, u64 x, u64 y, char op2, int fam) {
        if (!a || !x) return; int n = y ? 2 : 1; int ca = cls(a), cx = x == a ? 0 : cls(x), cy = y && y != x && y != a ? cls(y) : 0;
        double bo = P.hint.empty() ? 0 : (ca ? bon(a) : 0) + (cx ? bon(x) : 0) + (cy ? bon(y) : 0);
        double q = n + min(ca, 2) + min(cx, 2) + min(cy, 2) - bo; if (q >= thr) return;
        if (ca == 2 || cx == 2 || cy == 2) { q = n + (ca == 2 ? hq2(a) : ca) + (cx == 2 ? hq2(x) : cx) + (cy == 2 ? hq2(y) : cy) - bo; if (q >= thr) return; }
        hp.push_back(q); push_heap(hp.begin(), hp.end()); if (hp.size() > hcap) { pop_heap(hp.begin(), hp.end()); hp.pop_back(); } if (hp.size() == hcap) thr = hp[0];
        C.push_back(Cand{q, op, a, x, y, op2, fam, n, 0}); }
    double hq2(u64 m) const { double lm = fl2((double)m + 1), rel = lm * ilb; auto it = lower_bound(s.S.begin(), s.S.end(), m); u64 d = m; if (it != s.S.end()) d = min(d, *it - m); if (it != s.S.begin()) d = min(d, m - it[-1]); return hx(rel, fl2((double)d + 1) / max(1.0, lm), 0); }
    // every construction of n that is considered; deep = also the scans over one-step values
    void gen_(u64 n, vector<Cand>& C, bool deep, bool narrow = false) {
        C.clear(); hp.clear(); thr = 1e18; hcap = deep ? W.topC * 2 : max(10, W.beam * 4); const u64 L = P.L; const bool wd = W.wide && !narrow;
        for (u64 a : s.S) {
            if (a < n) {
                u64 d = n - a; if (wd || d <= n / 2 || cls(d) < 2) push(C, '+', a, d, 0, 0, ADD);
                if (a >= 2) { u64 q = n / a, r = n % a; if (q >= 2) { if (!r) push(C, '*', a, q, 0, 0, MUL); else { push(C, '*', a, q, r, '+', MULR); if ((u128)a * (q + 1) <= L) push(C, '*', a, q + 1, a - r, '-', MULS); } } }
            } else if (a > n) { u64 d = a - n; if (wd || d <= n / 2 || cls(d) < 2) push(C, '-', a, d, 0, 0, SUBA); }
            if (wd) { if (n + a <= L) push(C, '-', n + a, a, 0, 0, SUBX); if (a >= 2 && (u128)n * a <= L) push(C, '/', n * a, a, 0, 0, DIV); }
        }
        if (n % 2 == 0) push(C, '+', n / 2, n / 2, 0, 0, DBL); else if (n > 1) push(C, '+', n - 1, 1, 0, 0, INC);
        if (wd) {
            sortSP(); auto& Q = s.SP; auto nearest = [&](u64 z, auto f) { size_t k = lower_bound(Q.begin(), Q.end(), z) - Q.begin(); if (k < Q.size()) f(Q[k]); if (k) f(Q[k - 1]); };
            for (u64 a : s.S) if (a >= 2 && a < n) nearest(n / a, [&](u64 A) { if (has(A) || A < 2 || (u128)A * a > L) return; u64 p = A * a; if (p < n) push(C, '*', a, A, n - p, '+', NEAR); else if (p > n) push(C, '*', a, A, p - n, '-', NEAR); });
            { size_t k = lower_bound(Q.begin(), Q.end(), n) - Q.begin(); for (size_t j = k > 4 ? k - 4 : 0; j < min(Q.size(), k + 4); j++) { u64 A = Q[j]; if (has(A) || A == n) continue; if (A < n) push(C, '+', A, n - A, 0, 0, PADD); else push(C, '-', A, A - n, 0, 0, PADD); } }
            if (deep) for (u64 A : Q) {
                if (A < n) { u64 d = n - A; if (A >= d && cls(d) < 2) push(C, '+', A, d, 0, 0, PADD);
                    if (A >= 2) { u64 q = n / A, r = n - q * A; if (q >= 2) { if (!r) { if (A >= q) push(C, '*', A, q, 0, 0, PMUL); } else { if (cls(q) < 2 && cls(r) < 2) push(C, '*', A, q, r, '+', PMUL); if ((u128)A * (q + 1) <= L && cls(q + 1) < 2 && cls(A - r) < 2) push(C, '*', A, q + 1, A - r, '-', PMUL); } } } }
                if (n + A <= L && cls(n + A) < 2) push(C, '-', n + A, A, 0, 0, PADD);
            }
        }
    }
    void phi(u64 n, const Cand& c, double* f) const {
        fill(f, f + NF, 0.0); f[c.fam] = 1; double ln = lg(n), prog = (double)s.rem.size() / max<size_t>(1, P.tg.size()), mrel = 0; int k = NFAM; u64 ch[3] = {c.a, c.x, c.y}; u64 big = 0;
        for (int i = 0; i < 3; i++) { u64 m = ch[i]; if (!m || (i && m == ch[0]) || (i == 2 && m == ch[1])) continue; int q = cls(m); f[k + q]++; if (q == 2) { double r, nr, dv; feats(m, r, nr, dv, true); f[k + 3] += r; f[k + 4] += nr; f[k + 5] += dv; mrel = max(mrel, r); big = max(big, m); }
            if (q && m != n && binary_search(s.rem.begin(), s.rem.end(), m)) f[k + 6]++;
            if (q) f[k + 7] += lg(m) / 60; }
        f[k + 8] = mrel; f[k + 9] = big ? lg(big) / ln : 0; f[k + 10] = f[k + 2] * prog; f[k + 11] = f[k + 1] * prog; f[k + 12] = f[k + 3] * prog; f[k + 13] = c.nops;
    }
    // what else a new value is good for: links to the targets still open, other ways to make it, shape of the number
    void phx(u64 n, const Cand& c, double* f) const {
        fill(f, f + NX, 0.0); u64 ch[4] = {c.a, c.x, c.y, 0}; if (c.y) ch[3] = app(c.op, c.a, c.x); int nn = 0;
        for (int i = 0; i < 4; i++) { u64 m = ch[i]; if (!m || m == n || has(m)) continue; bool dup = false; for (int j = 0; j < i; j++) dup |= ch[j] == m; if (dup) continue; nn++;
            int add = 0, add1 = 0, div = 0, quo = 0, rm = 0, alt = 0;
            for (u64 t : s.rem) { if (t == n || t == m) continue; u64 d = t > m ? t - m : m - t; int q = cls(d); add += q == 0; add1 += q == 1; if (m > 1 && t > m) { u64 z = t % m; if (!z) { div++; quo += has(t / m); } else rm += has(z) || has(m - z); } }
            for (u64 a : s.S) { if (a < m && has(m - a) && a <= m - a) alt++; if (m + a <= P.L && has(m + a)) alt++; if (a > 1 && m % a == 0 && has(m / a) && a <= m / a) alt++; }
            f[0] += log1p(add); f[1] += log1p(add1); f[2] += log1p(div); f[3] += quo; f[4] += log1p(rm); f[5] += log1p(alt); f[6] += m <= 64; f[7] += __builtin_ctzll(m) / 10.0; f[8] += lg(m) / 60; for (const Item& z : s.stk) if (z.v == m) { f[9]++; break; } }
        f[10] = nn; f[11] = nn * lg(n) / 60; f[12] = nn * log1p((double)s.rem.size()) / 5; f[13] = f[10] ? (f[0] + f[2] + f[4]) / f[10] : 0; }
    double wphi(u64 n, const Cand& c) const { double f[NF]; phi(n, c, f); double z = 0; for (int i = 0; i < NF; i++) z += f[i] * W.w[i]; if (fin && !W.x.empty()) { double g[NX]; phx(n, c, g); for (int i = 0; i < NX; i++) z += g[i] * W.x[i]; } return z; }
    bool fin = false;   // final choice only: the target scan is too slow for the inner search
    bool wz() const { for (double v : W.w) if (v != 0) return false; return true; }
    void shortlist(u64 n, vector<Cand>& C, size_t keep) {
        size_t m = min(C.size(), hcap); partial_sort(C.begin(), C.begin() + m, C.end(), [](const Cand& a, const Cand& b) { return a.base < b.base; });
        C.resize(m); bool z = wz(); for (Cand& c : C) { c.base = cbase(c, true); c.sc = c.base + (z ? 0 : wphi(n, c)); }
        stable_sort(C.begin(), C.end(), [](const Cand& a, const Cand& b) { return a.sc < b.sc; });
        // distinct sets of operands only
        vector<Cand> D; for (Cand& c : C) { bool dup = false; for (Cand& d : D) if (d.a == c.a && d.x == c.x && d.y == c.y && d.op == c.op) { dup = true; break; } if (!dup) D.push_back(c); if (D.size() >= keep) break; } C.swap(D);
    }
    float* memo(u64 n) { u64 i = mix(n) & (mk.size() - 1); for (int k = 0; k < 16; k++, i = (i + 1) & (mk.size() - 1)) { if (mg[i] != gen) { mg[i] = gen; mk[i] = n; mv[i] = -1; return &mv[i]; } if (mk[i] == n) return &mv[i]; } return nullptr; }
    double ccost(const Cand& c, int depth) { double v = c.nops + search(c.a, depth + 1); if (c.x != c.a) v += search(c.x, depth + 1); if (c.y && c.y != c.x && c.y != c.a) v += search(c.y, depth + 1); return v; }
    static bool same(const Cand& a, const Cand& b) { return a.op == b.op && a.a == b.a && a.x == b.x && a.y == b.y && a.op2 == b.op2; }
    void withPlan(u64 n, vector<Cand>& C) { auto it = plan.find(n); if (it == plan.end()) return; for (Cand& c : C) if (same(c, it->second)) return; Cand c = it->second; c.base = cbase(c, true); c.sc = c.base; C.push_back(c); }
    double search(u64 n, int depth) {
        int q = cls(n); if (q < 2) return adj(n, q); float* m = memo(n); if (m && *m >= 0) return *m;
        const bool greedy = bud <= 0 || depth > 25;      // out of budget: follow one shrinking plan to the end, so every cost is one that can be realised
        if (depth > 120) return 1e5;
        bud--; nodes++; vector<Cand> C; auto it = greedy ? plan.find(n) : plan.end(); if (it != plan.end()) C.push_back(it->second); else { gen_(n, C, false, greedy); shortlist(n, C, greedy ? 1 : W.beam); if (!greedy) withPlan(n, C); }
        if (m) *m = 1e5f; double best = 1e9; int bi = -1;   // 1e5 marks "in progress": no cycles
        for (size_t i = 0; i < C.size(); i++) { double c = ccost(C[i], depth); if (c < best) best = c, bi = i; }
        if (best < 1e4) best = adj(n, best);
        if (float* m2 = memo(n)) { *m2 = (float)best; if (bi >= 0) mc[m2 - mv.data()] = C[bi]; } return best;
    }
    void keep(u64 v, int depth = 0) { if (depth > 130 || cls(v) < 2) return; u64 i = mix(v) & (mk.size() - 1); for (int k = 0; k < 16; k++, i = (i + 1) & (mk.size() - 1)) { if (mg[i] != gen) return; if (mk[i] != v) continue; if (mv[i] < 0 || mv[i] >= 1e5f) return; Cand c = mc[i]; auto f = plan.find(v); if (f != plan.end() && same(f->second, c)) return; plan[v] = c; keep(c.a, depth + 1); keep(c.x, depth + 1); if (c.y) keep(c.y, depth + 1); return; } }
    Rec direct(u64 n) const { for (u64 a : s.S) { if (a < n && has(n - a)) return {'+', n - a, a}; if (n + a <= P.L && has(n + a)) return {'-', n + a, a}; if (n % a == 0 && has(n / a)) return {'*', n / a, a}; if (a >= 1 && (u128)n * a <= P.L && has(n * a) && a > 1) return {'/', n * a, a}; if (n == 1) return {'/', a, a}; } return {'?', 0, 0}; }
    static u64 app(char o, u64 a, u64 b) { return o == '+' ? a + b : o == '-' ? a - b : o == '*' ? a * b : a / b; }
    struct Dec { u64 n; vector<Cand> C; vector<double> v; int pick; };
    // advance to the next real decision; false = finished
    bool next(Dec& D, int nA) {
        while (true) {
            if (s.stk.empty()) {
                if (s.rem.empty() || (maxPicks >= 0 && picks >= maxPicks)) return false; picks++; u64 t = 0; vector<pair<double, u64>> E;
                for (u64 v : s.rem) { if (s.inP.has(v)) { t = v; break; } E.push_back({hq(v, true), v}); }
                if (!t) { sort(E.begin(), E.end()); double b = 1e18; for (int i = 0; i < (int)min<size_t>(E.size(), W.topT); i++) { bud = W.budget; double c = search(E[i].second, 0) + 1e-3 * i; if (c < b) b = c, t = E[i].second; } }
                s.stk.push_back({t, false, {}}); }
            Item it = s.stk.back(); if (has(it.v)) { s.stk.pop_back(); continue; }
            if (it.set && has(it.r.a) && has(it.r.b)) { addVal(it.v, it.r); s.stk.pop_back(); continue; }
            if (s.inP.has(it.v)) { Rec r = direct(it.v); if (r.op == '?') { err = true; return false; } addVal(it.v, r); s.stk.pop_back(); continue; }
            if (it.set) { s.stk.back().set = false; }
            if (s.stk.size() > 400 || s.S.size() > 900) { err = true; return false; }
            D.n = it.v; gen_(it.v, D.C, true); vector<Cand> C2; for (Cand& c : D.C) { bool cyc = false; for (Item& z : s.stk) if (z.v == c.a || z.v == c.x || (c.y && z.v == c.y)) cyc = true; if (!cyc) C2.push_back(c); } D.C.swap(C2); shortlist(it.v, D.C, nA); withPlan(it.v, D.C);
            if (D.C.empty()) { err = true; return false; }
            D.v.clear(); double b = 1e18; D.pick = 0; bool z = wz() && W.x.empty(); fin = true;
            for (size_t i = 0; i < D.C.size(); i++) { bud = W.budget; double c = ccost(D.C[i], 0) + (z ? 0 : wphi(it.v, D.C[i])) + 1e-4 * i; if (noise > 0) c -= noise * -log(-log(rnd() * 0.999998 + 1e-6)); D.v.push_back(c); if (c < b) b = c, D.pick = i; }
            fin = false; return true;
        }
    }
    void apply(const Dec& D, int k) {
        const Cand& c = D.C[k]; Item& top = s.stk.back(); vector<u64> ch; if (plan.size() > 3000) plan.clear(); keep(c.a); keep(c.x); if (c.y) keep(c.y);
        if (c.y) { u64 p = app(c.op, c.a, c.x); top.set = true; top.r = {c.op2, p, c.y}; bool ph = has(p); if (!ph) { ch.push_back(c.y); s.stk.push_back({c.y, false, {}}); s.stk.push_back({p, true, {c.op, c.a, c.x}}); } else { s.stk.push_back({c.y, false, {}}); return; } }
        else { top.set = true; top.r = {c.op, c.a, c.x}; }
        double ha = hq(c.a, true), hb = hq(c.x, true); if (ha > hb) { if (hb) s.stk.push_back({c.x, false, {}}); if (ha) s.stk.push_back({c.a, false, {}}); } else { if (ha) s.stk.push_back({c.a, false, {}}); if (hb && c.x != c.a) s.stk.push_back({c.x, false, {}}); }
    }
    bool run() { Dec D; while (next(D, max(W.beam, 6))) apply(D, D.pick); return !err; }
    // finish at most H more targets (H<0: all); used after a forced choice
    bool runH(int H) { picks = 0; maxPicks = H; bool ok = run(); maxPicks = -1; return ok; }
    // estimated final size of a partial state: values so far + estimated cost of what is open
    double togo() { double v = 0; for (Item& i : s.stk) if (!has(i.v)) v += i.set ? 1 : hq(i.v, true); for (u64 t : s.rem) { bool on = false; for (Item& i : s.stk) if (i.v == t) on = true; if (!on) v += hq(t, true); } return v; }
};
static vector<Puz> loadP(const string& path) {       // plain text: id limit nstart starts ntargets targets
    vector<Puz> R; ifstream f(path); string l; while (getline(f, l)) { istringstream is(l); Puz p; size_t n; is >> p.id >> p.L >> n; p.st.resize(n); for (u64& v : p.st) is >> v; is >> n; p.tg.resize(n); for (u64& v : p.tg) is >> v; R.push_back(p); }
    if (const char* h = getenv("HINTS")) { unordered_map<string, size_t> ix; for (size_t i = 0; i < R.size(); i++) ix[R[i].id] = i; ifstream g(h); while (getline(g, l)) { istringstream is(l); string id; u64 v; float b; is >> id; auto it = ix.find(id); if (it != ix.end()) while (is >> v >> b) R[it->second].hint[v] = b; } }
    return R; }
int main(int argc, char** argv) {
    string mode = argv[1]; auto Ps = loadP(argv[2]); Weights W; if (string(argv[3]) != "-") W.load(argv[3]); int T = atoi(argv[4]); mutex mu; atomic<int> nx{0}; vector<thread> th;
    double noise = argc > 5 ? atof(argv[5]) : 0; int seed = argc > 6 ? atoi(argv[6]) : 1, reps = argc > 7 ? atoi(argv[7]) : 1;
    if (mode == "build") { auto work = [&] { for (int j; (j = nx++) < (int)Ps.size() * reps;) { const Puz& p = Ps[j / reps]; int sd = seed + j % reps; auto t0 = chrono::steady_clock::now(); Builder b(p, W, sd); b.noise = noise; bool ok = b.run(); double dt = chrono::duration<double>(chrono::steady_clock::now() - t0).count();
            lock_guard<mutex> g(mu); if (!ok) { printf("%s %d FAIL %zu %.2f\n", p.id.c_str(), sd, b.s.rem.size(), dt); continue; } printf("%s %d %zu %.2f |", p.id.c_str(), sd, b.s.prog.size(), dt); for (auto& e : b.s.prog) printf(" %c %llu %llu %llu", e.second.op, (unsigned long long)e.second.a, (unsigned long long)e.second.b, (unsigned long long)e.first); puts(""); } };
        for (int i = 0; i < T; i++) th.emplace_back(work); for (auto& t : th) t.join(); return 0; }
    if (mode == "beam") {      // argv: noise seed B K kappa : B partial programs, each extended K ways by one target, ranked by size + kappa * estimated rest
        int Bm = reps, K = argc > 8 ? atoi(argv[8]) : 4; double kap = argc > 9 ? atof(argv[9]) : 1; auto work = [&] { for (int j; (j = nx++) < (int)Ps.size();) { const Puz& p = Ps[j]; auto t0 = chrono::steady_clock::now();
            struct Nd { Builder b; double sc; u64 h; }; vector<unique_ptr<Nd>> A; A.push_back(make_unique<Nd>(Nd{Builder(p, W, seed), 0, 0})); unique_ptr<Nd> best; u64 sd = seed * 1000 + 1;
            while (!A.empty()) { vector<unique_ptr<Nd>> N; vector<u64> seen; int kk = A.size() == 1 ? Bm : K;
                for (auto& a : A) for (int k = 0; k < kk; k++) { auto n = make_unique<Nd>(*a); n->b.rs = mix(++sd * 7919 + 13) | 1; n->b.noise = k ? noise : 0; if (!n->b.runH(1)) continue;
                    u64 h = 0; for (u64 v : n->b.s.S) h += mix(mix(v) + 77); if (find(seen.begin(), seen.end(), h) != seen.end()) continue; seen.push_back(h); n->h = h; n->sc = n->b.s.prog.size() + kap * n->b.togo();
                    if (n->b.s.rem.empty()) { if (!best || n->b.s.prog.size() < best->b.s.prog.size()) best = move(n); } else N.push_back(move(n)); }
                // compare only states with equally many targets left would strand free targets; the estimate covers the difference
                sort(N.begin(), N.end(), [](auto& x, auto& y) { return x->sc < y->sc; }); if ((int)N.size() > Bm) N.resize(Bm); A.swap(N); }
            double dt = chrono::duration<double>(chrono::steady_clock::now() - t0).count(); lock_guard<mutex> g(mu); if (!best) { printf("%s %d FAIL 0 %.2f\n", p.id.c_str(), seed, dt); continue; } printf("%s %d %zu %.2f |", p.id.c_str(), seed, best->b.s.prog.size(), dt); for (auto& e : best->b.s.prog) printf(" %c %llu %llu %llu", e.second.op, (unsigned long long)e.second.a, (unsigned long long)e.second.b, (unsigned long long)e.first); puts(""); fflush(stdout); } };
        for (int i = 0; i < T; i++) th.emplace_back(work); for (auto& t : th) t.join(); return 0; }
    if (mode == "expert") {    // argv: noise seed statesPerPuzzle topA SETS follow. SETS: "id v v v ..." = values of cooled programs, one per line.
        // Teacher for any state S: S + V always contains every target, so the cost of a choice is |S + V| plus what it adds outside V, best V.  follow=1: take the teacher's choice and print the build instead.
        unordered_map<string, vector<unordered_map<u64, int>>> VS; { ifstream g(argv[9]); string l; while (getline(g, l)) { istringstream is(l); string id; u64 v; is >> id; auto& z = VS[id]; z.emplace_back(); while (is >> v) z.back().emplace(v, z.back().size() + 1); } }   // rank = place in the program
        int per = reps, topA = atoi(argv[8]); bool follow = argc > 10 && atoi(argv[10]); auto work = [&] { for (int j; (j = nx++) < (int)Ps.size();) { const Puz& p = Ps[j]; auto& V = VS[p.id]; if (V.empty()) continue;
            Builder c(p, W, seed); c.noise = noise; Builder::Dec D; int nd = 0; if (!follow) { Builder t(p, W, seed); t.noise = noise; while (t.next(D, topA)) { t.apply(D, D.pick); nd++; } if (t.err || !nd) continue; }
            u64 r = seed * 1000003ull + j * 7919 + 17; vector<char> take(nd, 0); for (int i = 0; i < per && nd; i++) { r = mix(r + i + 1); take[r % nd] = 1; }
            for (int d = 0; c.next(D, topA); d++) { int pick = D.pick; if (D.C.size() > 1 && (follow || (d < nd && take[d]))) { ostringstream o; o.precision(6); vector<string> L; bool z = c.wz() && W.x.empty(); double bc = 1e9; vector<double> left; for (auto& v : V) { double w = c.s.S.size() + v.size() + !v.count(D.n); for (u64 q : c.s.S) w -= v.count(q); left.push_back(w); }
                    for (size_t k = 0; k < D.C.size(); k++) { const Cand& q = D.C[k]; u64 ch[4] = {q.a, q.x, q.y, q.y ? Builder::app(q.op, q.a, q.x) : 0}; double cost = 1e9;
                        for (size_t j2 = 0; j2 < V.size(); j2++) { auto& v = V[j2]; auto rn = v.find(D.n); double w = left[j2];   // a new operand is free if the teacher program has it and makes it before n
                            for (int i = 0; i < 4; i++) { u64 m = ch[i]; if (!m || m == D.n || c.has(m)) continue; bool dup = false; for (int l = 0; l < i; l++) dup |= ch[l] == m; if (dup) continue;
                                auto it = v.find(m); if (it != v.end() && (rn == v.end() || it->second < rn->second)) continue; c.bud = W.budget; w += i == 3 ? 1 : c.search(m, 0); }
                            cost = min(cost, w); }
                        if (cost + 0.01 * k < bc) bc = cost + 0.01 * k, pick = k; if (follow) continue;
                        double f[NF], g2[NX]; c.phi(D.n, D.C[k], f); c.phx(D.n, D.C[k], g2); c.fin = true; double sc = D.v[k] - (z ? 0 : c.wphi(D.n, D.C[k])); c.fin = false;
                        o.str(""); o << p.id << ' ' << d << ' ' << nd << ' ' << k << ' ' << ((int)k == D.pick) << ' ' << cost << ' ' << sc; for (double x : f) o << ' ' << x; for (double x : g2) o << ' ' << x; L.push_back(o.str()); }
                    if (L.size() > 1) { lock_guard<mutex> g(mu); for (auto& x : L) puts(x.c_str()); fflush(stdout); } }
                c.apply(D, follow ? pick : D.pick); }
            if (follow) { size_t bv = 1e9; for (auto& v : V) bv = min(bv, v.size()); lock_guard<mutex> g(mu); printf("%s %d %zu 0 | teacher %zu starts %zu\n", p.id.c_str(), seed, c.err ? 999 : c.s.prog.size(), bv, p.st.size()); fflush(stdout); } } };
        for (int i = 0; i < T; i++) th.emplace_back(work); for (auto& t : th) t.join(); return 0; }
    if (mode == "collect") {   // argv: noise seed statesPerPuzzle topA H
        int per = reps, topA = argc > 8 ? atoi(argv[8]) : 8, H = argc > 9 ? atoi(argv[9]) : -1; auto work = [&] { for (int j; (j = nx++) < (int)Ps.size();) { const Puz& p = Ps[j];
            Builder c(p, W, seed); c.noise = noise; Builder::Dec D; int nd = 0; { Builder t(p, W, seed); t.noise = noise; while (t.next(D, topA)) { t.apply(D, D.pick); nd++; } if (t.err || !nd) continue; }
            u64 r = seed * 1000003ull + j * 7919 + 17; vector<char> take(nd, 0); for (int i = 0; i < per; i++) { r = mix(r + i + 1); take[r % nd] = 1; }
            for (int d = 0; c.next(D, topA); d++) { if (d < nd && take[d] && D.C.size() > 1) { ostringstream o; o.precision(6); bool z = c.wz(); size_t base = c.s.prog.size(); vector<string> L; bool ok = true;
                    for (size_t k = 0; k < D.C.size(); k++) { Builder b(c); b.noise = 0; b.apply(D, k); if (!b.runH(H)) { ok = ok && !b.s.rem.empty() && k > 1; if (!ok) break; continue; } double cost = b.s.prog.size() - base + (H >= 0 ? b.togo() : 0), sc = D.v[k] - (z ? 0 : c.wphi(D.n, D.C[k])); double f[NF]; c.phi(D.n, D.C[k], f);
                        o.str(""); o << p.id << ' ' << d << ' ' << nd << ' ' << k << ' ' << ((int)k == D.pick) << ' ' << cost << ' ' << sc; for (int i = 0; i < NF; i++) o << ' ' << f[i]; L.push_back(o.str()); }
                    if (ok && L.size() > 1) { lock_guard<mutex> g(mu); for (auto& x : L) puts(x.c_str()); fflush(stdout); } }
                c.apply(D, D.pick); } } };
        for (int i = 0; i < T; i++) th.emplace_back(work); for (auto& t : th) t.join(); return 0; }
    return 1;
}
