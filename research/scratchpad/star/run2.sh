export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1
python ev.py full8d "dict(time_limit=8.0,hub_stats=True)" > full8d.out 2>&1
python ev.py exact13 "dict(time_limit=8.0,hub_stats=True,matcher_kw=dict(residual=False,qcap=5_000_000))" "list(range(0,50,4))" > exact13.out 2>&1
OFF=1 python ev.py held8 "dict(time_limit=8.0,hub_stats=True)" > held8.out 2>&1
