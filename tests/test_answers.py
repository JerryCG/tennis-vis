"""The latest answers are kept as bytes. Each visitor must get the answer to their own question, and the room is limited."""

import datetime as dt

import pytest

import app as site
from tennisvis import answers

FEED = "/feed/network?tour=M&era=open"
FRONT = {"output": ".._pages_content.children..._pages_store.data..", "outputs": [{"id": "_pages_content", "property": "children"}, {"id": "_pages_store", "property": "data"}],
         "inputs": [{"id": "_pages_location", "property": p, "value": v} for p, v in (("pathname", "/"), ("search", ""))], "changedPropIds": ["_pages_location.pathname"], "state": []}
ZIP = {"Accept-Encoding": "gzip"}


@pytest.fixture
def browser(monkeypatch):
    monkeypatch.setattr(answers, "_answers", type(answers._answers)())
    monkeypatch.setattr(answers, "_used", 0)
    return site.server.test_client()


def test_the_second_visitor_gets_the_same_bytes(browser):
    first = browser.get(FEED, headers=ZIP)
    again = browser.get(FEED, headers=ZIP)
    assert len(answers._answers) == 1 and again.data == first.data and again.headers["Content-Encoding"] == "gzip"
    first.headers.pop("Date", None)         # gunicorn writes a new one each time
    assert dict(again.headers) == dict(first.headers)
    assert browser.get(FEED).get_json() and "Content-Encoding" not in browser.get(FEED).headers       # who cannot unpack gets it unpacked


def test_another_method_does_not_leave_an_empty_page(browser):
    page = "/_dash-update-component"
    for other in (lambda: browser.options(FEED, headers=ZIP), lambda: browser.head(FEED, headers=ZIP)):
        other()
        assert len(browser.get(FEED, headers=ZIP).data) > 1000
    for other in (browser.options, browser.get):
        other(page, json=FRONT, headers=ZIP)
        answer = browser.post(page, json=FRONT, headers=ZIP)
        assert answer.mimetype == "application/json" and len(answer.data) > 500


def test_errors_are_not_kept(browser):
    assert browser.get("/feed/network?tour=X", headers=ZIP).status_code == 400 and not answers._answers


def test_a_new_day_makes_new_answers(browser, monkeypatch):
    """Ages and "this season" depend on it."""
    browser.get(FEED, headers=ZIP)

    class Tomorrow(dt.date):
        @classmethod
        def today(cls):
            return dt.date.fromordinal(super().today().toordinal() + 1)
    monkeypatch.setattr(answers.dt, "date", Tomorrow)
    browser.get(FEED, headers=ZIP)
    assert len(answers._answers) == 2


def test_the_room_is_limited(browser, monkeypatch):
    monkeypatch.setattr(answers, "ROOM", 100_000)
    for i in range(300):
        browser.get(f"/feed/search?q=zq{i}", headers=ZIP)
    assert 20 < len(answers._answers) < 170 and answers._used <= 100_000
    assert answers._used == sum(len(body) + answers.SMALL for body, _ in answers._answers.values())


def test_a_huge_request_is_refused(browser):
    big = b"x" * (2 << 20)
    assert browser.post("/feed/search?q=a", data=big).status_code == 413
    assert browser.post("/_dash-update-component", data=big, content_type="application/json").status_code == 413
