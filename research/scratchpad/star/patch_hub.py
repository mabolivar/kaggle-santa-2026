p='/home/user/kaggle-santa-2026/src/santa/star_match.py'
s=open(p).read()
old='''        if self.collect_hubs:
            for v, k in zip(self.e_val[idx].tolist(), tg.tolist()):
                self.hubs.setdefault(v, set()).add(k)
'''
new='''        if self.collect_hubs:
            self._hub.append(np.stack([self.e_val[idx], tg], axis=1))
'''
assert old in s; s=s.replace(old,new)
old='''        self.hubs: dict[int, set] = {}
'''
new='''        self._hub: list = []  # (matched forward value, target) pairs
        self._anc: list = []  # (F3 residual anchor, target) pairs
'''
assert old in s; s=s.replace(old,new)
old='''            res.append(self._add(r, self.e_tgt[im], self.e_bc[im] + 4, im, np.full(len(im), code, np.int64), x))
'''
new='''            res.append(self._add(r, self.e_tgt[im], self.e_bc[im] + 4, im, np.full(len(im), code, np.int64), x))
            if self.collect_hubs:
                self._anc.append(np.stack([x, self.e_tgt[im]], axis=1))
'''
assert old in s; s=s.replace(old,new)
old='''        st["entries"] = st.get("entries", 0) + len(self.e_val)
'''
new='''        st["entries"] = st.get("entries", 0) + len(self.e_val)
        if collect_hubs:
            # forward values met by the backward stars of 1 / >= 2 distinct targets
            for name, parts in (("match", self._hub), ("anchor", self._anc)):
                if parts:
                    pairs = np.unique(np.concatenate(parts), axis=0)
                    _, cnt = np.unique(pairs[:, 0], return_counts=True)
                    st[name + "_vals"] = st.get(name + "_vals", 0) + len(cnt)
                    st[name + "_hubs"] = st.get(name + "_hubs", 0) + int((cnt >= 2).sum())
                    st[name + "_hub_max"] = max(st.get(name + "_hub_max", 0), int(cnt.max()))
'''
assert old in s; s=s.replace(old,new)
# policy: emitted histograms + collect flag
old='''            res = sm.match_all(rem, bounds=bounds, deadline=end_oracle)
'''
new='''            res = sm.match_all(rem, bounds=bounds, deadline=end_oracle, collect_hubs=hub_stats)
'''
assert old in s; s=s.replace(old,new)
old='''        stats[src] = stats.get(src, 0) + 1
        m = _emit_safe(m, n, stats)
        since += 1'''
new='''        stats[src] = stats.get(src, 0) + 1
        h = stats.setdefault("cost_" + src, {})
        h[tree_cost(n)] = h.get(tree_cost(n), 0) + 1
        m = _emit_safe(m, n, stats)
        since += 1'''
assert old in s; s=s.replace(old,new)
old='''          stats: dict | None = None, log: list | None = None, matcher_kw: dict | None = None) -> Program:
    """v2 cheapest-next loop; targets are priced by min(Planner, StarMatcher).'''
new='''          stats: dict | None = None, log: list | None = None, matcher_kw: dict | None = None,
          hub_stats: bool = False) -> Program:
    """v2 cheapest-next loop; targets are priced by min(Planner, StarMatcher).'''
assert old in s; s=s.replace(old,new)
open(p,'w').write(s)
