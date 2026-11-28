"""
Канареечная нагрузка: та самая, что мерилась в пробе 11 сентября. Отвечает
на вопрос «сколько займёт моя pandas-задача здесь» — секунды под потолком
CPU 50 %, пик памяти снимает узел с задания.
"""
import json, sys, time

steps, t0 = {}, time.perf_counter()

def step(name, fn):
    t = time.perf_counter()
    fn()
    steps[name] = round(time.perf_counter() - t, 3)
    print(f"{name}: {steps[name]} с", flush=True)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

N = 2_000_000
rng = np.random.default_rng(7)
df = pd.DataFrame({"k": rng.integers(0, 1000, N), "a": rng.standard_normal(N), "b": rng.standard_normal(N)})

def groupby():
    df.groupby("k").agg(a=("a", "mean"), b=("b", "std"), n=("a", "size"))

def rolling():
    df["a"].rolling(50).mean().sum()

def parquet():
    import pyarrow  # noqa: F401
    df.to_parquet("canary.parquet", index=False)
    pd.read_parquet("canary.parquet")

def polars_read():
    import polars as pl
    pl.read_parquet("canary.parquet").group_by("k").agg(pl.col("a").mean())

def scipy_solve():
    import scipy.linalg, scipy.fft
    m = rng.standard_normal((2000, 2000))
    scipy.linalg.solve(m, rng.standard_normal(2000))
    scipy.fft.fft(rng.standard_normal(4_000_000))

for name, fn in [("groupby", groupby), ("rolling", rolling), ("parquet", parquet),
                 ("polars", polars_read), ("scipy", scipy_solve)]:
    step(name, fn)
total = round(time.perf_counter() - t0, 3)
print("CANARY " + json.dumps({"seconds": total, "steps": steps, "python": sys.version.split()[0]}), flush=True)
