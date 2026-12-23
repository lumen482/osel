"""The example's own checks: python -m pytest"""

from pathlib import Path

import compare_judges
import make_data
import pytest

ROOT = Path(__file__).resolve().parents[1]
FILES = [str(ROOT / f"{name}.jsonl") for name in ("human", "judge_short", "judge_rubric")]


def test_committed_data_is_what_make_data_writes(tmp_path):
    make_data.main(tmp_path)
    for path in sorted(tmp_path.glob("*.jsonl")):
        assert path.read_bytes() == (ROOT / path.name).read_bytes()


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        (["--only", "fail"], "flips 4 worse, 20 better"),
        (["--only", "pass"], "flips 17 worse, 3 better"),
        ([], "flips 21 worse, 23 better"),
    ],
)
def test_flips(extra, expected, capsys):
    compare_judges.main([*FILES, *extra])
    assert expected in capsys.readouterr().out


def test_judge_that_skipped_an_answer_is_refused(tmp_path):
    rows = Path(FILES[2]).read_text(encoding="utf-8").splitlines()
    short = tmp_path / "short.jsonl"
    short.write_text("\n".join(rows[1:]) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="label different answers"):
        compare_judges.main([FILES[0], FILES[1], str(short)])


def test_label_that_people_never_used_is_refused(tmp_path):
    other = tmp_path / "other.jsonl"
    text = Path(FILES[2]).read_text(encoding="utf-8")
    other.write_text(text.replace('"fail"', '"Fail"'), encoding="utf-8")
    with pytest.raises(SystemExit, match="never uses: \\['Fail'\\]"):
        compare_judges.main([FILES[0], FILES[1], str(other)])
