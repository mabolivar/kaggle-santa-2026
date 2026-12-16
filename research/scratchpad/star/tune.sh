export OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1
SEL="list(range(0,50,4))"
python ev.py tA "dict(time_limit=8.0)" "$SEL" | tail -6
python ev.py tB "dict(time_limit=8.0,first_pool=1)" "$SEL" | tail -6
python ev.py tC "dict(time_limit=8.0,matcher_kw=dict(passes=2))" "$SEL" | tail -6
python ev.py tD "dict(time_limit=8.0,matcher_kw=dict(qcap=20000))" "$SEL" | tail -6
python ev.py tE "dict(time_limit=8.0,matcher_kw=dict(deep0=False,roots=24))" "$SEL" | tail -6
