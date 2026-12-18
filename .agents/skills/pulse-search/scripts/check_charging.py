"""Check a resource-replenishing Pulse against backward time-expanded DP."""
from math import inf

from check_bounds import require

# Directed edge -> (cost, duration, battery draw). Only arrival at R refills.
EDGES = {
    "SA": (1, 1, 3), "AR": (1, 1, 1), "RA": (1, 1, 1), "AT": (1, 1, 3),
    "ST": (12, 1, 2), "SX": (3, 2, 1), "XT": (4, 1, 3),
}


def pulse(edges, deadline, capacity):
    stack = [("S", 0, capacity, 0)]
    seen = {}
    best, witness = inf, None
    while stack:
        path, elapsed, energy, cost = stack.pop()
        vertex = path[-1]
        # Remaining costs are nonnegative. History has no further restrictions.
        key = (vertex, elapsed, energy)
        if cost >= best or cost >= seen.get(key, inf):
            continue
        seen[key] = cost
        if vertex == "T":
            best, witness = cost, path
            continue
        for (u, v), (price, duration, draw) in edges.items():
            if u != vertex or energy < draw or elapsed + duration > deadline:
                continue
            after = capacity if v == "R" else energy - draw
            stack.append((path + v, elapsed + duration, after, cost + price))
    return best, witness


def reference(edges, horizon, capacity):
    # Remaining time strictly decreases on each leg. Work from zero up.
    dp = {}
    for left in range(horizon + 1):
        for charge in range(capacity + 1):
            for vertex in "SAXRT":
                dp[vertex, left, charge] = 0 if vertex == "T" else inf
        for (u, v), (cost, time, energy) in edges.items():
            if time > left:
                continue
            for q in range(energy, capacity + 1):
                next_q = capacity if v == "R" else q - energy
                dp[u, left, q] = min(dp[u, left, q], cost + dp[v, left-time, next_q])
    return dp


def replay(edges, path, capacity, deadline):
    require(path.startswith("S") and path.endswith("T"), path)
    energy, cost, elapsed = capacity, 0, 0
    for a, b in zip(path, path[1:]):
        price, time, draw = edges[a+b]
        cost += price
        elapsed += time
        energy -= draw
        require(energy >= 0 and elapsed <= deadline, (path, a, b))
        if b == "R":
            energy = capacity
    return cost


def main():
    for k in range(11):
        dp = reference(EDGES, 20, k)
        for b in range(21):
            cost, path = pulse(EDGES, b, k)
            require(cost == dp["S", b, k], (b, k, path, cost))
            require((path is None) == (cost == inf), (b, k, path))
            if path:
                require(replay(EDGES, path, k, b) == cost, (b, k, path))
    require(pulse(EDGES, 4, 4) == (4, "SARAT"), "must revisit A")
    # K=3 leaves A empty. The tempting R-T shortcut cannot be reached.
    shortcut = dict(EDGES, RT=(1, 1, 1))
    require(pulse(shortcut, 3, 3) == (12, "ST"), "premature refill")
    require(pulse(shortcut, 3, 4) == (3, "SART"), "exact battery boundary")
    print("231 charging cases plus refill boundary checks passed.")


if __name__ == "__main__":
    main()
