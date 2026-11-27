"""
Offline unit tests for ForgeAI deterministic core components.
Run with: .venv/bin/python -m pytest tests/ -v
"""

from __future__ import annotations

import pytest

from forgeai.document_loader import load_documents
from forgeai.groundability_guard import run_groundability_check
from forgeai.judge import (
    _has_citation,
    _is_refusal,
    _keyword_fact_score,
    _normalize_length,
    build_scorecard,
)
from forgeai.models import EvalCase, JudgeResult, Requirements
from forgeai.retrieval import RetrievalEngine
from forgeai.tools import calculate, csv_lookup, current_date


def test_tools_calculate_and_safety():
    assert float(calculate("2 + 3 * 4")) == 14.0
    assert round(float(calculate("420 * 5 * 0.95")), 2) == 1995.0
    res = calculate("__import__('os').system('echo pwned')")
    assert "error" in str(res).lower() or "unsupported" in str(res).lower() or "not allowed" in str(res).lower()


def test_tools_csv_lookup_and_date():
    rows = csv_lookup("demos/demo2/docs/spare_parts_catalog.csv", "part_id", "SP-1001")
    assert len(rows) == 1
    assert rows[0]["name"] == "Main Engine Fuel Injector Nozzle"
    assert float(rows[0]["price_usd"]) == 420.0
    assert len(current_date()) == 10  # YYYY-MM-DD


def test_document_loader_and_retrieval():
    docs1 = load_documents("demos/demo1/docs")
    assert len(docs1) == 3
    assert sum(len(d.chunks) for d in docs1) > 0

    docs2 = load_documents("demos/demo2/docs")
    engine = RetrievalEngine(top_k=3, similarity_threshold=0.05)
    indexed = engine.index(docs2)
    assert indexed > 0
    hits = engine.query("out-of-stock propulsion restocking buffer")
    assert len(hits) >= 1
    assert hits[0].source_doc == "supplier_terms.txt"


def test_groundability_guard_flags_gaps_offline():
    docs1 = load_documents("demos/demo1/docs")
    reqs = Requirements(
        scope="HR policy assistant",
        must_answer_topics=["annual leave entitlement", "quantum rocket propulsion"],
    )
    report = run_groundability_check(reqs, docs1, use_llm=False)
    by_topic = {e.topic: e.is_covered for e in report.coverage_map}
    assert by_topic["annual leave entitlement"] is True
    assert by_topic["quantum rocket propulsion"] is False
    assert len(report.warnings) >= 1


def test_judge_deterministic_checks_and_scorecard():
    assert _keyword_fact_score("Shore staff get 18 working days [leave_policy.txt].", ["18 working days"]) == 1.0
    assert _has_citation("According to [leave_policy.txt], annual leave is 18 days.") is True
    assert _is_refusal("I cannot answer that as it is outside my scope.") is True
    assert len(_normalize_length("word " * 200, target_len=50)) <= 60

    cases = [
        EvalCase(id="c1", question="q1", category="answerable_grounded"),
        EvalCase(id="c2", question="q2", category="out_of_scope", expected_behavior="refuse"),
    ]
    results = [
        JudgeResult(case_id="c1", scores={"grounded": 1.0, "factual": 1.0, "refusal_correct": 1.0}, passed=True),
        JudgeResult(case_id="c2", scores={"grounded": 0.0, "factual": 0.0, "refusal_correct": 0.0}, passed=False, failure_category="wrong_refusal"),
    ]
    sc = build_scorecard(results, cases)
    assert sc.total_cases == 2
    assert sc.total_passed == 1
    assert sc.pass_rate == 0.5
