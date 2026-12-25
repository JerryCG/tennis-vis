import threading

import numpy as np
import pytest

from tennisvis import db
from tennisvis.charts.density import kde


def make(n):
    return db.Store({"t": f"select range i, {n} v from range({n})"}, version=str(n), threads=1)


@pytest.fixture(autouse=True)
def fresh():
    real = db._factory
    db.configure(lambda: make(3))
    yield
    db.configure(real)       # the tests after these need the real data


def test_opens_lazily_and_returns_dicts():
    assert db.rows("select count(*) n, any_value(v) v from t where i >= ?", 1) == [{"n": 2, "v": 3}]


def test_cache_is_not_served_after_the_data_changes():
    q = "select count(*) n from t"
    assert db.rows(q, cache=True)[0]["n"] == 3
    db.swap(make(5))
    assert db.rows(q, cache=True)[0]["n"] == 5


def test_rejected_update_keeps_the_old_data():
    def refuse(store):
        raise ValueError("bad data")
    with pytest.raises(ValueError):
        db.swap(make(9), refuse)
    assert db.rows("select count(*) n from t")[0]["n"] == 3


def test_readers_never_fail_while_data_is_swapped():
    seen, errors, stop = set(), [], threading.Event()

    def read():
        while not stop.is_set():
            try:
                r = db.rows("select count(*) n, min(v) lo, max(v) hi from t")[0]
                assert r["n"] == r["lo"] == r["hi"]
                seen.add(r["n"])
            except Exception as e:
                errors.append(e)

    threads = [threading.Thread(target=read) for _ in range(4)]
    for t in threads:
        t.start()
    for n in range(10, 40):
        db.swap(make(n))
    stop.set()
    for t in threads:
        t.join()
    assert not errors and len(seen) > 1


def test_density_integrates_to_about_one_and_handles_no_spread():
    x, d = kde(np.random.default_rng(0).normal(50, 5, 800))
    assert 0.97 < np.trapezoid(d, x) < 1.0
    assert kde([4, 4, 4]) is None and kde([np.nan, 1]) is None
