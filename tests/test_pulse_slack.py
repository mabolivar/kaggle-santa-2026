"""U3 (pulse_slack): slack identity, projection soundness, reuse safety, ablation correctness."""
import sys
import unittest
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_reference import relaxed_helpers  # noqa: E402
from santa.helper_pulse import decide  # noqa: E402
from santa.pulse_slack import (ARMS, ProjectionCache, SlackIndex, run_arm,  # noqa: E402
                               slack_step)
from santa.pulse_types import FEASIBLE, INFEASIBLE, UNKNOWN, Limits, Query, replay_recipes  # noqa: E402
from santa.target_pulse import all_recipes, exact_search  # noqa: E402

L = 10
F = frozenset


def tiny_cases():
    V = range(1, L + 1)
    for size in (1, 2):
        for s in combinations(V, size):
            for m in (1, 2, 3):
                for t in combinations([v for v in V if v not in s], m):
                    yield F(s), F(t)


class TestSlackIdentity(unittest.TestCase):
    def test_named_cases(self):
        b = 4
        cases = {   # label: (S, D, v, x, y, f)  with v = x op y legal at limit 10
            "f0 operands in S": ({2}, {4, 6}, 4, 2, 2, 0),          # 4 = 2 + 2
            "f0 operand from other demand": ({2}, {4, 6}, 6, 4, 2, 0),   # 6 = 4 + 2
            "f1 repeated operand": ({2}, {4, 6}, 6, 3, 3, 1),       # 6 = 3 + 3, 3 counted once
            "f1": ({2}, {4, 6}, 6, 8, 2, 1),                        # 6 = 8 - 2
            "f2": ({2}, {4, 6}, 6, 1, 5, 2),                        # 6 = 1 + 5
            "operand equal to v": ({2}, {4, 6}, 4, 4, 1, 2),        # 4 = 4 * 1: v and 1 new
            "operand v, other in S": ({1, 2}, {4, 6}, 4, 4, 1, 1),  # 4 = 4 / 1 with 1 a start
        }
        for label, (S, D, v, x, y, f_want) in cases.items():
            S, D = F(S), F(D)
            self.assertIn((x, y), {(r.left, r.right) for r in all_recipes(v, L)}
                          | {(r.right, r.left) for r in all_recipes(v, L)}, label)
            s = b - len(D)
            f, D2 = slack_step(S, D, v, x, y)
            self.assertEqual(f, f_want, label)
            self.assertEqual(len(D2), len(D) - 1 + f, label)
            self.assertEqual((b - 1) - len(D2), s - f, label)

    def test_zero_and_negative_slack(self):
        S, D = F({2}), F({4, 8})
        # zero slack: b = |D|; only f = 0 arcs keep s' >= 0
        f, D2 = slack_step(S, D, 8, 4, 4)
        self.assertEqual((f, 1 - len(D2)), (0, 0))
        f, D2 = slack_step(S, D, 8, 4, 2)
        self.assertEqual(f, 0)
        f, D2 = slack_step(S, D, 4, 3, 1)
        self.assertEqual(f, 2)
        self.assertLess(1 - len(D2), 0)                  # s' = -2: the cardinality cut
        # exact_search never shows the hook a state with negative slack
        seen = []

        class Spy(SlackIndex):
            def dominated(self, D, left):
                seen.append(left - len(D))
                return super().dominated(D, left)
        ix = Spy({2}, L, project=False)
        exact_search({2}, {7, 9, 10}, L, 8, order=True, index=ix)
        self.assertTrue(seen)
        self.assertGreaterEqual(min(seen), 0)

    def test_identity_all_arcs(self):
        """Every reverse arc of every tiny state: |D'| = |D| - 1 + f and s' = s - f."""
        n = 0
        for size in (1, 2):
            for s0 in combinations(range(1, L + 1), size):
                S = F(s0)
                rest = [v for v in range(1, L + 1) if v not in S]
                for m in (1, 2, 3):
                    for d in combinations(rest, m):
                        D = F(d)
                        for v in D:
                            for r in all_recipes(v, L):
                                f, D2 = slack_step(S, D, v, r.left, r.right)
                                self.assertEqual(D2, (D - {v}) | (F((r.left, r.right)) - S))
                                self.assertEqual(len(D2), len(D) - 1 + f)
                                self.assertIn(f, (0, 1, 2))
                                n += 1
        self.assertGreater(n, 10000)


class TestProjectionSemantics(unittest.TestCase):
    def test_oracle_matches_reference_on_projections(self):
        """decide(Query(S | G, Q, Q), k) against independent BFS for every Q <= D, |Q| <= 2."""
        n = 0
        for S, D in [(F({2}), F({7, 9, 10})), (F({3}), F({1, 7, 8})), (F({2, 5}), F({1, 8, 9})),
                     (F({4}), F({3, 5, 9})), (F({7}), F({1, 2, 4})), (F({1, 3}), F({5, 6, 10}))]:
            for m in (1, 2, 3):
                for q in combinations(sorted(D), m):
                    Q = F(q)
                    starts = S | (D - Q)
                    h = relaxed_helpers(starts, Q, L, contract=True)
                    for k in (0, 1, 2):
                        d = decide(Query(starts, Q, Q, L), k)
                        want = FEASIBLE if (h is not None and h <= k) else INFEASIBLE
                        self.assertEqual(d.status, want, (sorted(S), sorted(D), q, k))
                        if d.status == FEASIBLE:
                            self.assertTrue(Q <= replay_recipes(starts, d.recipes, L))
                            self.assertLessEqual(sum(r.result not in Q for r in d.recipes), k)
                        n += 1
        self.assertGreater(n, 100)

    def test_projection_of_feasible_program_is_feasible(self):
        """Skipping granted writes of a real witness leaves <= s paid helpers for every Q."""
        for S, T in [(F({2}), F({7, 9, 10})), (F({3}), F({1, 7, 8})), (F({7}), F({1, 2, 4}))]:
            w, recs, _ = exact_search(S, T, L, 8, order=True)
            D = F(T - S)
            s = w - len(D)
            for m in (1, 2, 3):
                for q in combinations(sorted(D), m):
                    Q = F(q)
                    kept = [r for r in recs if r.result not in (D - Q)]
                    have = replay_recipes(S | (D - Q), kept, L)
                    self.assertTrue(Q <= have)
                    self.assertLessEqual(sum(r.result not in D for r in kept), s)
                    self.assertEqual(decide(Query(S | (D - Q), Q, Q, L), s).status, FEASIBLE)

    def test_max_is_sound_and_sum_is_unsafe(self):
        """For D = {a, b}: each granted projection needs <= the joint helpers (max is sound),
        but the two projection needs can sum above the joint need (sum is unsafe)."""
        unsafe = None
        n = 0
        for S, T in tiny_cases():
            if len(T) != 2:
                continue
            a, b = sorted(T)
            hj = relaxed_helpers(S, T, L, contract=True)
            if hj is None:
                continue
            ha = relaxed_helpers(S | {b}, F({a}), L, contract=True)
            hb = relaxed_helpers(S | {a}, F({b}), L, contract=True)
            self.assertLessEqual(max(ha, hb), hj, (S, T))
            n += 1
            if unsafe is None and ha + hb > hj:
                unsafe = (S, T, ha, hb, hj)
        self.assertGreater(n, 100)
        self.assertIsNotNone(unsafe)


class TestProjectQuery(unittest.TestCase):
    def test_screen_against_bfs(self):
        """project_query proofs vs the independent BFS on tiny helper queries (|G| = 2, 3)."""
        from santa.pulse_slack import project_query
        proofs = 0
        for S, T in tiny_cases():
            if len(T) < 2 or len(S) != 1:
                continue
            h = relaxed_helpers(S, T, L, contract=True)
            for k in (0, 1):
                st, Q, _ = project_query(Query(S, T, T, L), k, qmax=2)
                self.assertNotEqual(st, UNKNOWN)
                if st == INFEASIBLE:
                    self.assertTrue(h is None or h > k, (S, T, k, Q))
                    proofs += 1
        self.assertGreater(proofs, 50)


class TestReuse(unittest.TestCase):
    def test_converse_and_grants(self):
        c = ProjectionCache()
        S = F({2})
        # {1, 4} from {2}: each one write, jointly two. Store a failure of the pair at k = 0
        # under a hypothetical context and check it never answers singletons or other grants.
        kp = ProjectionCache.key(S, F(), F({1, 4}), L)
        c.store(kp, _dec(INFEASIBLE, 0), F({1, 4}))
        self.assertEqual(c.lookup(kp, 0), INFEASIBLE)
        self.assertIsNone(c.lookup(ProjectionCache.key(S, F(), F({1}), L), 0))
        self.assertIsNone(c.lookup(ProjectionCache.key(S, F(), F({4}), L), 0))
        self.assertIsNone(c.lookup(ProjectionCache.key(S, F({1}), F({4}), L), 0))   # changed grant
        self.assertIsNone(c.lookup(ProjectionCache.key(S, F(), F({1, 4}), 12), 0))  # other limit
        # and the true answers: each singleton is feasible at 0, so a transfer would be wrong
        self.assertEqual(decide(Query(S, F({1}), F({1}), L), 0).status, FEASIBLE)
        self.assertEqual(decide(Query(S, F({4}), F({4}), L), 0).status, FEASIBLE)
        w, _, _ = exact_search(S, {1, 4}, L, 4)
        self.assertEqual(w, 2)

    def test_round_up(self):
        c = ProjectionCache()
        k = ProjectionCache.key(F({3}), F({5}), F({8}), L)
        c.store(k, _dec(INFEASIBLE, 2), F({8}))
        self.assertEqual(c.lookup(k, 0), INFEASIBLE)
        self.assertEqual(c.lookup(k, 2), INFEASIBLE)
        self.assertIsNone(c.lookup(k, 3))
        k2 = ProjectionCache.key(F({3}), F(), F({8}), L)
        c.store(k2, _dec(FEASIBLE, 3, exhausted=1, helpers=2), F({8}))
        self.assertEqual(c.lookup(k2, 1), INFEASIBLE)   # budgets 0..1 excluded on the way
        self.assertEqual(c.lookup(k2, 2), FEASIBLE)     # witness used 2 helpers
        self.assertEqual(c.lookup(k2, 5), FEASIBLE)

    def test_unknown_never_stored_or_cut(self):
        ix = SlackIndex({2}, L, reuse=ProjectionCache(), limits=Limits(max_nodes=0))
        D = F({7, 9, 10})
        self.assertIsNone(ix.dominated(D, 5))       # s = 2: oracle interrupted -> no cut
        self.assertGreater(ix.st["oracle_unknown"], 0)
        # only completed answers are stored (a goal already closed needs no node)
        self.assertEqual(len(ix.reuse), ix.st["oracle_feasible"] + ix.st["oracle_infeasible"])
        self.assertEqual(ix.st["proj_cuts"], 0)

    def test_interrupted_search_is_unknown(self):
        for name in ("ordered_zero_proj_reuse", "join2_bound_zero_proj_reuse", "join2_bound_proj"):
            w, recs, st, status = run_arm(name, {2}, {7, 9, 10}, L, 8, limits=Limits(max_nodes=20))
            self.assertEqual((w, status), (None, "unknown"))


def _dec(status, k, exhausted=None, helpers=0):
    from santa.pulse_types import Decision, Recipe
    recs = tuple(Recipe("+", 1, 1, 90 + i) for i in range(helpers))
    if exhausted is None:
        exhausted = k if status == INFEASIBLE else -1
    return Decision(status, "relaxed", k, None, recs, exhausted)


class TestAblationAgainstBFS(unittest.TestCase):
    def test_arms_match_bfs_and_cuts_are_true(self):
        """All arms on all 5,430 cases; every logged cut checked against independent truth."""
        arms = ["ordered_acct", "ordered_zero_proj_reuse", "join2_bound_proj", "join2_bound_dom_zero"]
        state, proj = {}, {}
        cuts = 0
        for S, T in tiny_cases():
            h = relaxed_helpers(S, T, L, contract=True)
            want = None if h is None else len(T) + h
            for name in arms:
                log = []
                w, recs, st, status = run_arm(name, S, T, L, L - len(S), log=log)
                self.assertEqual((status, w), ("decided", want), (name, S, T))
                if w is not None:
                    self.assertTrue(T <= replay_recipes(S, recs, L))
                for D, left, Q, s in log:
                    if (S, D) not in state:
                        hh = relaxed_helpers(S, D, L, contract=True)
                        state[S, D] = None if hh is None else len(D) + hh
                    self.assertTrue(state[S, D] is None or state[S, D] > left, (S, D, left))
                    k = (S | (D - Q), Q)
                    if k not in proj:
                        proj[k] = relaxed_helpers(*k, L, contract=True)
                    self.assertTrue(proj[k] is None or proj[k] > s, (S, D, Q, s))
                    cuts += 1
        self.assertGreater(cuts, 1000)

    def test_accounting_reproduces_cardinality_bound(self):
        for S, T in [(F({2}), F({7, 9, 10})), (F({3}), F({1, 7, 8})), (F({2, 5}), F({1, 8, 9}))]:
            for base in ("ordered", "join2_bound"):
                a = run_arm(base, S, T, L, 8)
                b = run_arm(base + "_acct", S, T, L, 8)
                self.assertEqual(a[0], b[0])
                self.assertEqual(a[2]["expanded"], b[2]["expanded"])
                self.assertEqual(a[2]["calls"], b[2]["calls"])

    def test_owner_regressions(self):
        for name in ARMS:
            self.assertEqual(run_arm(name, {4}, {12, 16}, 16, 4)[0], 2, name)
            self.assertEqual(run_arm(name, {2}, {1, 4}, 10, 4)[0], 2, name)


if __name__ == "__main__":
    unittest.main()
