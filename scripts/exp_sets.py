"""Teacher programs as value sets, own work only. exp_sets.py OUT PUZ.txt BASE.csv [engine .out files...]   Several per puzzle; sets more than 4% longer than the best are dropped."""
import sys
sys.path[:0] = ["src", "scripts"]
import cool_data as C
from santa.io import load_submission
from santa.path_relinking import lift

def order(p, V):
    """Values in an order in which each can be made from earlier ones: rounds of one-step closure."""
    O = list(dict.fromkeys(p.starting_values)); S = set(O); left = set(V) - S
    while left:
        new = [n for n in left if any((n > a and n - a in S) or n + a in S or (n % a == 0 and n // a in S) or n * a in S for a in O)]
        assert new, (p.id, len(left)); O += sorted(new); S.update(new); left -= set(new)
    return O

ids = {l.split()[0] for l in open(sys.argv[2])} - C.bad; S = load_submission(sys.argv[3]); V = {i: [set(lift(C.P[i], S[i])[0]) | set(C.P[i].starting_values)] for i in ids}
for f in sys.argv[4:]:
    for i, v in C.read_cooled(f).items():
        if i in V and set(C.P[i].targets) <= v: V[i].append(v | set(C.P[i].starting_values))
n = 0
with open(sys.argv[1], "w") as f:
    for i in sorted(V):
        b = min(map(len, V[i]))
        for v in V[i]:
            if len(v) <= 1.04 * b: n += 1; f.write(i + " " + " ".join(map(str, order(C.P[i], v))) + "\n")
print(len(V), "puzzles", n, "sets")
