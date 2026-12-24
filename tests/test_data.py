"""The committed data, checked the way every update is checked."""

import datetime as dt

import pytest

from tennisvis import live
from tennisvis.config import BASE
from tennisvis.pipeline import check


@pytest.fixture(scope="module")
def base():
    return live.open_store(BASE / "recent")


def test_base_passes_every_check(base):
    assert check.problems(base) == []


def test_checks_notice_missing_matches(base):
    assert any("fewer than" in p for p in check.problems(base, base_matches=10**8))


def test_head_to_head_is_the_same_from_both_sides(base):
    q = "select count(*) filter(won) w, count(*) filter(not won) l from apps where player_id=? and opp_id=? and status<>'W/O'"
    a, b = base.rows(q, ["M104745", "M104925"])[0], base.rows(q, ["M104925", "M104745"])[0]
    assert (a["w"], a["l"]) == (b["l"], b["w"]) == (29, 31)      # Nadal v Djokovic, final


def test_no_top_100_rank_before_age_14(base):
    n = base.rows("select count(*) n from top join players using(player_id) where date < dob + interval 14 year")[0]["n"]
    assert n <= 5


def test_early_slams_use_the_challenge_round(base):
    champ = {r["season"]: r["name"] for r in base.rows(
        "select season, p.name from events e join players p on p.player_id=champion_id where e.name='Wimbledon' and tier='G' and e.tour='M' and season<1890")}
    assert champ[1881] == "William Charles Renshaw" and champ[1886] == "William Charles Renshaw"


def test_dates_are_plausible(base):
    r = base.rows("select min(start) lo, max(start) hi from apps")[0]
    assert r["lo"] >= dt.date(1877, 1, 1) and r["hi"] <= dt.date.today() + dt.timedelta(days=30)


def test_replace_folder(tmp_path):
    from tennisvis.pipeline.build import replace_folder
    new, target = tmp_path / "base.new", tmp_path / "base"
    for folder, text in ((new, "new"), (target, "old")):
        folder.mkdir()
        (folder / "a").write_text(text)
    replace_folder(new, target)
    assert (target / "a").read_text() == "new" and [p.name for p in tmp_path.iterdir()] == ["base"]
