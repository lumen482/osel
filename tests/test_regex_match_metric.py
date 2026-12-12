from __future__ import annotations

import pytest

from osel.errors import MetricError
from osel.metrics import RegexMatch, resolve_metric
from osel.schema import Example


def ex(ref: object = r"\d{4}-\d{2}-\d{2}", has_ref: bool = True) -> Example:
    return Example("id", "q", ref, {}, has_ref)


def test_regex_match_full_match_and_non_match() -> None:
    m = RegexMatch()
    assert m.name == "regex_match"
    assert m.version == "1"
    assert m.higher_is_better is True
    assert m.score("2026-12-12", ex()) == 1.0
    assert m.score("2026-12-12T10:00", ex()) == 0.0
    assert m.score("20 26", ex()) == 0.0


def test_regex_match_rejects_invalid_pattern() -> None:
    with pytest.raises(MetricError):
        RegexMatch().score("anything", ex("[unclosed"))


def test_regex_match_requires_a_reference() -> None:
    with pytest.raises(MetricError):
        RegexMatch().score("2026-12-12", ex(has_ref=False))


def test_regex_match_is_resolved_by_name() -> None:
    assert resolve_metric("regex_match").name == "regex_match"
    assert resolve_metric({"use": "regex_match"}).score("abc", ex(r"a.c")) == 1.0
