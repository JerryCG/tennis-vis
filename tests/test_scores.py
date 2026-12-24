import pytest

from tennisvis.pipeline.names import key, repair, slug
from tennisvis.pipeline.scores import parse


@pytest.mark.parametrize("score, expected", [
    ("6-4 6-4", ("", 2, 0, 12, 8, 0, 0)),
    ("6-7(5) 7-6(2) 6-3", ("", 2, 1, 19, 16, 1, 1)),
    ("6-4 3-6 [10-7]", ("", 2, 1, 9, 10, 1, 0)),
    ("6-4 2-1 RET", ("RET", 1, 0, 8, 5, 0, 0)),
    ("70-68 6-3", ("", 2, 0, 76, 71, 0, 0)),
    ("W/O", ("W/O", None, None, None, None, None, None)),
    ("RET", ("RET", None, None, None, None, None, None)),
    (None, ("?", None, None, None, None, None, None)),
])
def test_scores(score, expected):
    assert parse(score) == expected


def test_names_compare_across_spellings():
    assert key("Félix Auger-Aliassime") == key("Felix Auger Aliassime")
    assert key("Qinwen Zheng") == key("Zheng Qinwen")
    assert repair("JoÃ£o Fonseca") == "João Fonseca"
    assert slug("Dorothea Lambert-Chambers") == "dorothea-lambert-chambers"
