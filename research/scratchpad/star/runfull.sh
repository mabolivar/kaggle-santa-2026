export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1
python ev.py full8b "dict(time_limit=8.0,hub_stats=True)" > full8b.out 2>&1
python ev.py full24 "dict(time_limit=24.0,hub_stats=True)" > full24.out 2>&1
