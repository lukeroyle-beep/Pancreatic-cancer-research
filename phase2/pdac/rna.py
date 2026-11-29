"""Re-tabulate archived synthetic RNA outcomes; never design or fold RNA.

This independently written reader emits aggregates only. The queue must enforce
the owner pause before calling this module on a real archive.
"""
from __future__ import annotations

import csv
import hashlib
import io
import random
import sqlite3
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

ARCHIVE_SHA256 = "e8d326a068dcebced14ca727869d1323405b37da26020e913b6c4ac0370a14cd"
EXPECTED = {"rows": 3920, "pairs": 1960, "structures": 1884, "parameter_cells": 49}
METHODS = ("locked2C", "rndC")
PROTOCOL = "pcr005-archived-v1"
BOOTSTRAP_SEED = 20261129
MAX_BYTES = 2 * 1024 * 1024


def _bytes(path, fixture):
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("RNA input exceeds the 2 MiB budget")
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if not fixture and digest != ARCHIVE_SHA256:
        raise ValueError("Archived table checksum mismatch")
    return raw, digest


def _outcome(flag, gap):
    """Exact archived binary endpoint, with independent Decimal sign check."""
    missing = {"", "NA", "NaN", "nan", "timeout", "ambiguous"}
    if flag in missing or gap in missing:
        reason = ("timeout" if "timeout" in (flag, gap) else
                  "ambiguous" if "ambiguous" in (flag, gap) else "missing")
        return None, reason
    if flag not in {"0", "1"}:
        raise ValueError("Invalid Turner outcome label")
    try:
        energy = Decimal(gap)
    except InvalidOperation as exc:
        raise ValueError("Invalid Turner energy value") from exc
    if not energy.is_finite():
        return None, "nonfinite"
    value = int(flag)
    if value != int(energy > 0):
        raise ValueError("Turner label and signed energy disagree")
    return value, "window_boundary" if abs(energy) == 5 else "tie" if energy == 0 else "observed"


def _read(path, fixture):
    raw, digest = _bytes(path, fixture)
    reader = csv.reader(io.StringIO(raw.decode("utf-8"), newline=""))
    header = next(reader)
    lengths = [i for i, label in enumerate(header) if label == "n"]
    needed = ("param_counter", "seed", "ss", "algo", "turner_design", "turner_ddg")
    if len(lengths) != 2 or any(header.count(k) != 1 for k in needed):
        raise ValueError("Unsupported archive schema")
    index = {k: header.index(k) for k in needed}
    groups = defaultdict(dict)
    statuses = {method: Counter() for method in METHODS}
    count = 0
    for row in reader:
        count += 1
        if count > 4000 or len(row) != len(header):
            raise ValueError("Unexpected RNA row count or width")
        target = row[index["ss"]]
        if row[lengths[0]] != row[lengths[1]] or int(row[lengths[0]]) != len(target):
            raise ValueError("Target length columns disagree")
        balance = 0
        for char in target:
            if char not in ".()":
                raise ValueError("Invalid dot-bracket target")
            balance += (char == "(") - (char == ")")
            if balance < 0:
                raise ValueError("Unbalanced target")
        if balance:
            raise ValueError("Unbalanced target")
        cell, seed = row[index["param_counter"]], row[index["seed"]]
        if not cell or not seed:
            raise ValueError("Missing pair identity")
        key = (cell, seed)
        method = row[index["algo"]]
        if method not in METHODS or method in groups[key]:
            raise ValueError("Unexpected or duplicate method within a pair")
        value, state = _outcome(row[index["turner_design"]], row[index["turner_ddg"]])
        statuses[method][state] += 1
        groups[key][method] = (target, value)
    if not groups:
        raise ValueError("Empty RNA input")
    pairs = []
    for (cell, seed), methods in sorted(groups.items()):
        if set(methods) != set(METHODS):
            raise ValueError("Incomplete target pair; analysis stopped")
        left, right = (methods[m] for m in METHODS)
        if left[0] != right[0]:
            raise ValueError("Pair target identity mismatch")
        pairs.append((cell, seed, left[0], left[1], right[1]))
    counts = {"rows": count, "pairs": len(pairs), "structures": len({p[2] for p in pairs}),
              "parameter_cells": len({p[0] for p in pairs})}
    if not fixture and counts != EXPECTED:
        raise ValueError("Published archive integrity counts disagree")
    return pairs, counts, digest, statuses


def _interval(values):
    ordered = sorted(values)
    def quantile(q):
        pos = (len(ordered) - 1) * q
        lower = int(pos)
        upper = min(lower + 1, len(ordered) - 1)
        return ordered[lower] + (ordered[upper] - ordered[lower]) * (pos - lower)
    return [quantile(0.025), quantile(0.975)]


def _cluster_ci(pairs, column, reps, seed, equal_weight=False):
    groups = defaultdict(list)
    for pair in pairs:
        groups[pair[column]].append(pair[3] - pair[4])
    if len(groups) < 2:
        return None
    clusters = [(sum(v), len(v)) for _, v in sorted(groups.items())]
    rng = random.Random(seed)
    sampled = []
    for _ in range(reps):
        chosen = [clusters[rng.randrange(len(clusters))] for _ in clusters]
        value = (sum(s / n for s, n in chosen) / len(chosen) if equal_weight
                 else sum(s for s, _ in chosen) / sum(n for _, n in chosen))
        sampled.append(100 * value)
    return _interval(sampled)


def analyze(path, fixture=False, bootstrap_reps=2000):
    """Return aggregate counts, signed paired effect and prespecified sensitivities.

    Missing outcomes remain in the intended denominator, stop point inference,
    and yield identification bounds. No incomplete pair is silently discarded.
    """
    if not 100 <= bootstrap_reps <= 10000:
        raise ValueError("Bootstrap replicate count must be between 100 and 10000")
    pairs, counts, digest, statuses = _read(path, fixture)
    n = len(pairs)
    table = {"both_success": 0, "locked_only": 0, "random_only": 0, "neither": 0, "unresolved_pairs": 0}
    table_key = {(1, 1): "both_success", (1, 0): "locked_only", (0, 1): "random_only", (0, 0): "neither"}
    successes = {"locked2C": 0, "rndC": 0}
    missing = {"locked2C": 0, "rndC": 0}
    lower = upper = 0
    for _, _, _, left, right in pairs:
        table[table_key[(left, right)] if left is not None and right is not None else "unresolved_pairs"] += 1
        for method, value in zip(METHODS, (left, right)):
            successes[method] += value == 1
            missing[method] += value is None
        lower += (left if left is not None else 0) - (right if right is not None else 1)
        upper += (left if left is not None else 1) - (right if right is not None else 0)
    seed_cells = defaultdict(set)
    structure_cells = defaultdict(set)
    for cell, seed, structure, _, _ in pairs:
        seed_cells[seed].add(cell)
        structure_cells[structure].add(cell)
    result = {
        "protocol_revision": PROTOCOL,
        "evidence_class": "synthetic_fixture" if fixture else "published_outputs_retabulated",
        "input_sha256": digest, "counts": counts,
        "status": "blocked_missing_outcomes" if table["unresolved_pairs"] else "verified_aggregate",
        "paired_table": table,
        "methods": {m: {"successes": successes[m], "intended_denominator": n,
                         "observed_denominator": n - missing[m], "missing": missing[m],
                         "success_percent": 100 * successes[m] / n if not missing[m] else None,
                         "row_states": dict(statuses[m])} for m in METHODS},
        "difference_pp_locked_minus_random": None,
        "difference_identification_bounds_pp": [100 * lower / n, 100 * upper / n],
        "reuse": {"distinct_seeds": len(seed_cells),
                  "seeds_in_multiple_parameter_cells": sum(len(v) > 1 for v in seed_cells.values()),
                  "structures_in_multiple_parameter_cells": sum(len(v) > 1 for v in structure_cells.values()),
                  "extra_target_draws": n - counts["structures"]},
        "uncertainty": None, "equal_weight_structure_difference_pp": None,
    }
    if table["unresolved_pairs"]:
        return result
    difference = 100 * (successes["locked2C"] - successes["rndC"]) / n
    by_target = defaultdict(list)
    for _, _, target, left, right in pairs:
        by_target[target].append(left - right)
    result["difference_pp_locked_minus_random"] = difference
    result["equal_weight_structure_difference_pp"] = 100 * sum(sum(v) / len(v) for v in by_target.values()) / len(by_target)
    result["uncertainty"] = {
        "method": "paired cluster percentile bootstrap; ratio of sums for draw estimand",
        "replicates": bootstrap_reps, "seed": BOOTSTRAP_SEED,
        "structure_cluster_95_interval_pp": _cluster_ci(pairs, 2, bootstrap_reps, BOOTSTRAP_SEED),
        "equal_structure_weight_95_interval_pp": _cluster_ci(pairs, 2, bootstrap_reps, BOOTSTRAP_SEED + 1, True),
        "seed_block_sensitivity_95_interval_pp": _cluster_ci(pairs, 1, bootstrap_reps, BOOTSTRAP_SEED + 2),
        "parameter_cell_block_sensitivity_95_interval_pp": _cluster_ci(pairs, 0, bootstrap_reps, BOOTSTRAP_SEED + 3),
        "scope": "conditional synthetic benchmark only; sensitivities do not establish a population CI or remove crossed dependence",
    }
    if not fixture:
        result["published_rounded_comparison"] = {
            m: {"published_percent": published,
                "compatible_with_nearest_integer_rounding": abs(100 * successes[m] / n - published) < 0.5}
            for m, published in zip(METHODS, (73, 45))}
    return result


def independent_check(path, fixture=False):
    """Separate CSV-dictionary/SQLite path for counts and paired successes.

    Does not call _read, _outcome, analyze, or the bootstrap implementation.
    No sequences or individual outcomes leave this function.
    """
    raw, digest = _bytes(path, fixture)
    stream = io.StringIO(raw.decode("utf-8"), newline="")
    header = next(csv.reader(stream))
    if header.count("n") != 2:
        raise ValueError("Independent check: expected two length columns")
    positions = [i for i, h in enumerate(header) if h == "n"]
    header[positions[0]], header[positions[1]] = "length_a", "length_b"
    for key in ("ss", "algo", "param_counter", "seed", "turner_design", "turner_ddg"):
        if header.count(key) != 1:
            raise ValueError("Independent check: invalid schema")
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE rows(cell TEXT, seed TEXT, target TEXT, method TEXT, outcome INT, UNIQUE(cell,seed,method))")
        for row in csv.DictReader(stream, fieldnames=header):
            if None in row or None in row.values():
                raise ValueError("Independent check: row width")
            if row["length_a"] != row["length_b"] or int(row["length_a"]) != len(row["ss"]):
                raise ValueError("Independent check: target length")
            if row["algo"] not in ("locked2C", "rndC") or not row["param_counter"] or not row["seed"]:
                raise ValueError("Independent check: pair identity")
            unknown = {"", "NA", "NaN", "nan", "timeout", "ambiguous"}
            value = None
            if row["turner_design"] not in unknown and row["turner_ddg"] not in unknown:
                if row["turner_design"] not in ("0", "1"):
                    raise ValueError("Independent check: label")
                try:
                    gap = Decimal(row["turner_ddg"])
                except InvalidOperation as exc:
                    raise ValueError("Independent check: energy") from exc
                if gap.is_finite():
                    value = int(row["turner_design"])
                    if (value == 1) != (gap > Decimal("0")):
                        raise ValueError("Independent check: sign")
            try:
                db.execute("INSERT INTO rows VALUES(?,?,?,?,?)", (row["param_counter"], row["seed"], row["ss"], row["algo"], value))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Independent check: duplicate method") from exc
        bad = db.execute("SELECT COUNT(*) FROM (SELECT cell,seed FROM rows GROUP BY cell,seed HAVING COUNT(*) != 2 OR COUNT(DISTINCT target) != 1)").fetchone()[0]
        if bad:
            raise ValueError("Independent check: incomplete or mismatched pairs")
        row_count, structures, cells = db.execute("SELECT COUNT(*), COUNT(DISTINCT target), COUNT(DISTINCT cell) FROM rows").fetchone()
        counts = {"rows": row_count, "pairs": row_count // 2, "structures": structures, "parameter_cells": cells}
        if row_count == 0 or row_count > 4000 or (not fixture and counts != EXPECTED):
            raise ValueError("Independent check: unexpected counts")
        contingency = {"both_success": 0, "locked_only": 0, "random_only": 0, "neither": 0, "unresolved_pairs": 0}
        names = {(1, 1): "both_success", (1, 0): "locked_only", (0, 1): "random_only", (0, 0): "neither"}
        rows = db.execute("SELECT a.outcome,b.outcome,COUNT(*) FROM rows a JOIN rows b USING(cell,seed) WHERE a.method='locked2C' AND b.method='rndC' GROUP BY a.outcome,b.outcome")
        for left, right, total in rows:
            contingency[names.get((left, right), "unresolved_pairs")] += total
        successes = dict(db.execute("SELECT method,COALESCE(SUM(outcome),0) FROM rows GROUP BY method"))
        # SQL constructs the paired effect first, then averages within targets.
        # Never let SQL AVG silently drop unresolved pairs from an estimand.
        difference = equal_structure = None
        if not contingency["unresolved_pairs"]:
            db.execute("CREATE VIEW paired AS SELECT a.target, a.outcome-b.outcome AS delta FROM rows a JOIN rows b USING(cell,seed) WHERE a.method='locked2C' AND b.method='rndC'")
            difference = db.execute("SELECT 100.0*SUM(delta)/COUNT(*) FROM paired").fetchone()[0]
            equal_structure = db.execute("SELECT 100.0*AVG(target_mean) FROM (SELECT target, AVG(delta) AS target_mean FROM paired GROUP BY target)").fetchone()[0]
        return {"input_sha256": digest, "counts": counts, "paired_table": contingency,
                "successes": successes,
                "difference_pp_locked_minus_random": difference,
                "equal_weight_structure_difference_pp": equal_structure}
    finally:
        db.close()
