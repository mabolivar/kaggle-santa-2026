"""Wave 6 T2, post-freeze ADDITIVE validation (not part of the frozen hashes): open intervals [exhausted+1, inf)
with exhausted >= 0 are checked against the brute-force oracle. No practice data."""
from santa import w6_t2 as T
from test_w6_t2 import FIX, _tiny_cases


def test_open_intervals_with_positive_lower_bound_contain_truth():
    n_open_pos = 0
    for max_nodes in range(2, 30):
        for starts, G, limit, V in FIX:
            h = T.helper_interval(starts, G, limit, cap_s=20.0, max_nodes=max_nodes)
            Htrue = V - len(set(G) - set(starts))
            assert h["lo"] <= Htrue and (h["hi"] is None or Htrue <= h["hi"]), (starts, G, limit, max_nodes, h)
            if h["hi"] is None and h["lo"] >= 1:
                n_open_pos += 1
    assert n_open_pos >= 5, n_open_pos


def test_open_cost_intervals_separation_sign():
    seen = 0
    for s, p1, p2, G, truth in _tiny_cases():
        for max_nodes in range(1, 30):
            c1 = T.action_cost(s, p1, G, 20.0, max_nodes=max_nodes)
            c2 = T.action_cost(s, p2, G, 20.0, max_nodes=max_nodes)
            for c, t in ((c1, truth[0]), (c2, truth[1])):
                assert c["cost_lo"] <= t and (c["cost_hi"] is None or t <= c["cost_hi"])
            o = T.separate(c1["cost_lo"], c1["cost_hi"], c2["cost_lo"], c2["cost_hi"])["outcome"]
            if o in ("a", "b") and (c1["cost_hi"] is None or c2["cost_hi"] is None):
                seen += 1
            if o == "a":
                assert truth[0] < truth[1]
            if o == "b":
                assert truth[1] < truth[0]
    print("separations involving an open interval:", seen)
