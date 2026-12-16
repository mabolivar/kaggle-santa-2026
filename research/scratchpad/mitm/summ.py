import sys, json, collections
rs = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
fam = collections.defaultdict(lambda: [0, 0, 0, 0])
inv = 0; T = 0; rss = 0
band = collections.defaultdict(lambda: [0, 0, 0, 0, 0])  # targets, oracle priced, oracle<planner, sum planner, sum emitted-when-oracle
for r in rs:
    if not r['valid']: inv += 1; continue
    f = fam[r['family']]; f[0] += r['v2']; f[1] += r['n']; f[2] += min(r['n'], r['v2']); f[3] += 1
    T += r['s']; rss = max(rss, r['rss_mb'])
    for e in r['log']:
        b = 40 if e['bits'] < 45 else 50 if e['bits'] < 55 else 60
        if e['bits'] < 30: b = 0
        x = band[b]; x[0] += 1
        if e['oracle'] not in (None, 'unpriced'):
            x[1] += 1
        if e['src'] == 'oracle':
            x[2] += 1; x[3] += e['planner']; x[4] += e['emitted']
tot = [sum(f[i] for f in fam.values()) for i in range(4)]
print('puzzles', tot[3], 'invalid', inv, 'v2', tot[0], 'mitm', tot[1], 'min(mitm,v2)', tot[2], 's/puzzle %.1f' % (T / max(1, tot[3])), 'peak rss MB', rss)
for k, f in sorted(fam.items()): print('  %-15s n=%2d v2 %5d mitm %5d min %5d (%+.1f%%)' % (k, f[3], f[0], f[1], f[2], 100 * (f[1] - f[0]) / f[0]))
print('band: targets emitted | oracle-found(<planner) | chosen oracle | planner cost of those -> oracle cost')
for b, x in sorted(band.items()): print('  %2d-bit: %4d | %4d | %4d | %5d -> %5d (saved %d, %.2f/target)' % (b, x[0], x[1], x[2], x[3], x[4], x[3] - x[4], (x[3] - x[4]) / max(1, x[2])))
