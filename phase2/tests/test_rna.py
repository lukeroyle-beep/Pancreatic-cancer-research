"""Hand-constructed outcomes only; no author rows or sequences."""
import csv
import io
from pathlib import Path

import pytest

from pdac.rna import analyze, independent_check

FIXTURE = Path(__file__).parents[1] / "fixtures" / "rna.csv"


def edited(tmp_path, mutate):
    rows = list(csv.reader(io.StringIO(FIXTURE.read_text())))
    mutate(rows)
    path = tmp_path / "changed.csv"
    with path.open("w", newline="") as stream:
        csv.writer(stream).writerows(rows)
    return path


def test_known_paired_counts_and_sign():
    result = analyze(FIXTURE, fixture=True, bootstrap_reps=100)
    assert result["counts"] == {"rows": 10, "pairs": 5, "structures": 4, "parameter_cells": 2}
    assert result["paired_table"] == {"both_success": 1, "locked_only": 2, "random_only": 1, "neither": 1, "unresolved_pairs": 0}
    assert result["difference_pp_locked_minus_random"] == 20
    assert result["methods"]["locked2C"]["successes"] == 3
    assert result["methods"]["rndC"]["successes"] == 2
    assert result["equal_weight_structure_difference_pp"] == 0
    assert result["reuse"]["extra_target_draws"] == 1
    assert result["reuse"]["seeds_in_multiple_parameter_cells"] == 2
    check = independent_check(FIXTURE, fixture=True)
    assert check["counts"] == result["counts"]
    assert check["paired_table"] == result["paired_table"]
    assert check["difference_pp_locked_minus_random"] == pytest.approx(result["difference_pp_locked_minus_random"], abs=1e-10)
    assert check["equal_weight_structure_difference_pp"] == pytest.approx(result["equal_weight_structure_difference_pp"], abs=1e-10)
    assert check["successes"] == {m: result["methods"][m]["successes"] for m in ("locked2C", "rndC")}


def test_tie_and_censoring_keep_endpoint():
    result = analyze(FIXTURE, fixture=True, bootstrap_reps=100)
    assert result["methods"]["locked2C"]["row_states"]["tie"] == 1
    assert result["methods"]["rndC"]["row_states"]["tie"] == 1
    assert result["methods"]["locked2C"]["row_states"]["window_boundary"] == 1
    assert result["methods"]["rndC"]["row_states"]["window_boundary"] == 1


def test_reversing_labels_reverses_effect(tmp_path):
    def swap(rows):
        for row in rows[1:]:
            row[5] = "rndC" if row[5] == "locked2C" else "locked2C"
    path = edited(tmp_path, swap)
    result = analyze(path, fixture=True, bootstrap_reps=100)
    assert result["difference_pp_locked_minus_random"] == -20
    assert independent_check(path, fixture=True)["difference_pp_locked_minus_random"] == -20


def test_row_order_and_rerun_do_not_change_estimate(tmp_path):
    path = edited(tmp_path, lambda rows: rows.__setitem__(slice(1, None), list(reversed(rows[1:]))))
    original = analyze(FIXTURE, fixture=True, bootstrap_reps=100)
    reordered = analyze(path, fixture=True, bootstrap_reps=100)
    original.pop("input_sha256")
    reordered.pop("input_sha256")
    assert original == reordered
    assert analyze(path, fixture=True, bootstrap_reps=100) == analyze(path, fixture=True, bootstrap_reps=100)


@pytest.mark.parametrize("reader", [analyze, independent_check])
def test_singleton_rejected_not_unpaired(reader, tmp_path):
    path = edited(tmp_path, lambda rows: rows.pop())
    with pytest.raises(ValueError, match="[Ii]ncomplete"):
        reader(path, fixture=True)


@pytest.mark.parametrize("reader", [analyze, independent_check])
def test_duplicate_method_rejected(reader, tmp_path):
    path = edited(tmp_path, lambda rows: rows.append(rows[1][:]))
    with pytest.raises(ValueError, match="[Dd]uplicate"):
        reader(path, fixture=True)


@pytest.mark.parametrize("reader", [analyze, independent_check])
def test_wrong_sign_control_fails(reader, tmp_path):
    path = edited(tmp_path, lambda rows: rows[1].__setitem__(7, "-5.0"))
    with pytest.raises(ValueError, match="[Ss]ign|signed"):
        reader(path, fixture=True)


@pytest.mark.parametrize("reader", [analyze, independent_check])
def test_both_length_columns_are_checked(reader, tmp_path):
    path = edited(tmp_path, lambda rows: rows[1].__setitem__(3, "8"))
    with pytest.raises(ValueError, match="[Ll]ength"):
        reader(path, fixture=True)


def test_missingness_preserved_and_stops_point_inference(tmp_path):
    def change(rows):
        rows[1][6:8] = ["timeout", ""]
        rows[4][6:8] = ["ambiguous", ""]
    path = edited(tmp_path, change)
    result = analyze(path, fixture=True, bootstrap_reps=100)
    assert result["status"] == "blocked_missing_outcomes"
    assert result["paired_table"]["unresolved_pairs"] == 2
    assert result["difference_pp_locked_minus_random"] is None
    assert result["difference_identification_bounds_pp"] == [-20, 20]
    assert result["uncertainty"] is None
    assert result["methods"]["locked2C"]["intended_denominator"] == 5
    assert result["methods"]["locked2C"]["row_states"]["timeout"] == 1
    assert result["methods"]["rndC"]["row_states"]["ambiguous"] == 1
    check = independent_check(path, fixture=True)
    assert check["paired_table"] == result["paired_table"]
    assert check["difference_pp_locked_minus_random"] is None
    assert check["equal_weight_structure_difference_pp"] is None


@pytest.mark.parametrize("reader", [analyze, independent_check])
def test_fixture_cannot_impersonate_archive(reader):
    with pytest.raises(ValueError, match="checksum"):
        reader(FIXTURE)


def test_tiny_positive_gap_uses_exact_sign_not_posthoc_threshold(tmp_path):
    path = edited(tmp_path, lambda rows: rows[1].__setitem__(7, "0.00000000001"))
    assert analyze(path, fixture=True, bootstrap_reps=100)["difference_pp_locked_minus_random"] == 20


def test_independent_repeated_structure_nonzero_sensitivity(tmp_path):
    def change(rows):
        rows[7][6:8] = ["1", "0.1"]
    path = edited(tmp_path, change)
    primary = analyze(path, fixture=True, bootstrap_reps=100)
    independent = independent_check(path, fixture=True)
    assert primary["difference_pp_locked_minus_random"] == 40
    assert primary["equal_weight_structure_difference_pp"] == 25
    assert independent["difference_pp_locked_minus_random"] == 40
    assert independent["equal_weight_structure_difference_pp"] == 25
