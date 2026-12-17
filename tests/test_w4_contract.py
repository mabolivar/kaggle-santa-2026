import io
import lzma
import unittest

from santa import w4_contract as C
from santa.verify import InvalidProgram, check_program


class TestContract(unittest.TestCase):
    def test_action_canonical_and_legal(self):
        a = C.make_action("+", 3, 1, 8)
        b = C.make_action("+", 1, 3, 8)
        self.assertEqual(a, b)
        self.assertEqual(a["inputs"], [1, 3])
        self.assertNotEqual(C.make_action("-", 3, 1, 8)["action_id"], C.make_action("/", 3, 1, 8)["action_id"])
        for bad in [("-", 1, 3), ("/", 3, 2), ("*", 3, 3), ("+", 0, 1), ("^", 1, 1)]:
            with self.assertRaises(C.ContractError):
                C.make_action(*bad, 8)

    def test_fixture_tiny_optimum(self):
        f = C.FIXTURE_TINY
        d, path = C.relaxed_optimum(f["starts"], f["goals"], f["limit"])
        self.assertEqual(d, f["optimum"])
        self.assertEqual(sorted(path), f["optimal_values"])
        # after 2, both 3 and 4 are optimal next values
        for nxt in (3, 4):
            d2, _ = C.relaxed_optimum([1, 2, nxt], f["goals"], f["limit"])
            self.assertEqual(1 + 1 + d2, f["optimum"])
        # a diversion to 5 from {1,2,3} when only 4 remains wastes one write
        d_direct, _ = C.relaxed_optimum([1, 2, 3], [4], 8)
        d_div, _ = C.relaxed_optimum([1, 2, 3, 5], [4], 8)
        self.assertEqual(d_direct, 1)
        self.assertEqual(1 + d_div, d_direct + 1)

    def test_physical_overwrite_fixture(self):
        p, good, bad = C.fixture_physical_overwrite()
        self.assertEqual(check_program(p, good), 3)
        with self.assertRaises(InvalidProgram):
            check_program(p, bad)

    def _state(self, **over):
        f = dict(parent="p", split="train", episode=0, step=2, prefix_hash="x", registers=[1, 2, None],
                 seen_targets=[3], remaining_goals=[4], value_limit=8, live_outs=[[0, 1]], suffix_uses=[],
                 free_slots=[2], local_goals=[4], budget=10, scope="physical_residual")
        f.update(over)
        return C.make_state(**f)

    def test_roundtrip_and_fail_closed(self):
        big = 10 ** 30 + 7
        s = self._state(registers=[1, big, None], value_limit=10 ** 31)
        line = C.dumps(s)
        self.assertIn(f'"{big}"', line)
        self.assertEqual(C.loads(line, "state"), s)
        with self.assertRaises(C.ContractError):
            C.loads(line.replace('"step":"2"', '"step":"3"'), "state")          # tampered -> hash mismatch
        with self.assertRaises(C.ContractError):
            C.loads(line, "query")                                              # wrong kind
        with self.assertRaises(C.ContractError):
            self._state(scope="global")                                         # bad scope
        with self.assertRaises(C.ContractError):
            C.make_state(parent="p")                                            # missing fields
        a = C.make_action("*", 2, 3, 8)
        self.assertEqual(C.loads(C.dumps(a), "action"), a)

    def test_state_hash_sensitive(self):
        self.assertNotEqual(self._state()["state_key"], self._state(registers=[2, 1, None])["state_key"])
        self.assertNotEqual(self._state()["state_key"], self._state(seen_targets=[])["state_key"])
        self.assertNotEqual(self._state()["state_key"], self._state(scope="relaxed_full")["state_key"])

    def test_query_result_episode(self):
        q = C.make_query(state_key="s", candidate_set_hash="c", action_id="a", scope="relaxed_full",
                         proof_status="EXACT", lower=3, upper=3, witness_ref=None, solver_config={"cap": 5},
                         cpu=0.1, reason="")
        self.assertEqual(C.loads(C.dumps(q), "query"), q)
        with self.assertRaises(C.ContractError):
            C.make_query(**{**{k: q[k] for k in C._FIELDS["query"]}, "proof_status": "PROVED"})
        r = C.make_result(id="x", arm="B", seed=0, baseline=10, raw=9, retained=9, replay_status="ok",
                          cost_breakdown={"lns": 1.0}, failure_reason=None, program_hash="h", artifact_path="a")
        self.assertEqual(C.loads(C.dumps(r), "result"), r)
        e = C.make_episode(parent="p", split="train", episode=0, policy_version="v", beta=0.5, step=0,
                           state_key="s", proposed_action="a", executed_action="b", expert_queried=True,
                           parent_snapshot="snap", intervention=None)
        self.assertEqual(C.loads(C.dumps(e), "episode"), e)

    def test_synthetic_split_deterministic(self):
        a = C.synthetic_split([1], [3, 4], 8)
        self.assertEqual(a, C.synthetic_split([1], [4, 3], 8))
        self.assertIn(a, ("train", "heldout"))
        splits = [C.synthetic_split([1], [g], 64) for g in range(2, 60)]
        self.assertTrue(0 < splits.count("heldout") < len(splits))

    def test_v19b_reader_filters_and_checks(self):
        import tempfile, os
        data = b'id,program\nscored_1,"[[""+"",0,0,1]]"\nscored_2,"[]"\n'
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.csv.xz")
            with lzma.open(p, "wb") as f:
                f.write(data)
            import hashlib
            h = hashlib.sha256(data).hexdigest()
            out = C.read_v19b_rows(p, ["scored_1"], expected_sha=h)
            self.assertEqual(list(out), ["scored_1"])
            self.assertEqual(out["scored_1"], [("+", 0, 0, 1)])
            with self.assertRaises(C.ContractError):
                C.read_v19b_rows(p, ["scored_1"], expected_sha="0" * 64)
            with self.assertRaises(C.ContractError):
                C.read_v19b_rows(p, ["scored_9"], expected_sha=h)


if __name__ == "__main__":
    unittest.main()
