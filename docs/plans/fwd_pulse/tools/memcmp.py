import sys, tracemalloc, importlib.util, random
sys.path.insert(0, "/home/user/wt3/fwd-impl/src")
import santa.fwd_pulse as new
spec = importlib.util.spec_from_file_location("santa.fwd_pulse_old", sys.argv[1])
old = importlib.util.module_from_spec(spec); sys.modules[spec.name] = old; spec.loader.exec_module(old)
rng = random.Random(3)
S = frozenset(rng.sample(range(2, 400), 30)); T = frozenset(rng.sample(range(400, 4000), 12))
for name, mod, kw in (("old", old, {}), ("new", new, dict(max_queue=10**9, forced=False))):
    tracemalloc.start()
    eng = mod._Engine(S, T, 4000, cap_s=8.0, dominance=True, canonical=False, R=64, lb=False,
                      completion=False, completion_share=0.2, dive=2, decide_limits=None,
                      on_incumbent=None, initial_U=None, **kw)
    r = eng.run()
    cur, peak = tracemalloc.get_traced_memory(); tracemalloc.stop()
    print(name, "heap", len(eng.heap), "bytes/queued", round(cur / max(1, len(eng.heap))), "MB", round(cur/2**20))
