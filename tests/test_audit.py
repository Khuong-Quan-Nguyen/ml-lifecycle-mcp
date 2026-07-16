import json

import pytest

from ml_lifecycle_mcp.audit import AuditLogger


@pytest.fixture
def logger(tmp_path):
    return AuditLogger(log_path=tmp_path / "audit_log.jsonl")


def test_successful_call_is_logged(logger):
    with logger.record("some_tool", {"values": [1, 2, 3], "horizon": 2}) as ctx:
        ctx["output_summary"] = {"ok": True}

    entries = logger.read_all()
    assert len(entries) == 1
    entry = entries[0]
    assert entry["tool"] == "some_tool"
    assert entry["status"] == "success"
    assert entry["output_summary"] == {"ok": True}
    assert entry["duration_ms"] >= 0


def test_default_summary_does_not_leak_list_contents(logger):
    with logger.record("some_tool", {"values": [1, 2, 3, 4, 5]}):
        pass

    entry = logger.read_all()[0]
    # Only shape info (type/length), not the raw values, unless log_values=True.
    assert entry["input_summary"]["values"] == {"type": "list", "length": 5}


def test_log_values_true_preserves_raw_input(tmp_path):
    logger = AuditLogger(log_path=tmp_path / "audit_log.jsonl", log_values=True)
    with logger.record("some_tool", {"values": [1, 2, 3]}):
        pass

    entry = logger.read_all()[0]
    assert entry["input_summary"] == {"values": [1, 2, 3]}


def test_failed_call_is_logged_with_error_and_reraised(logger):
    with pytest.raises(ValueError):
        with logger.record("some_tool", {"x": 1}):
            raise ValueError("boom")

    entry = logger.read_all()[0]
    assert entry["status"] == "error"
    assert "boom" in entry["error"]


def test_entries_are_valid_json_lines(logger):
    with logger.record("tool_a", {"x": 1}):
        pass
    with logger.record("tool_b", {"y": 2}):
        pass

    lines = logger.log_path.read_text().strip().splitlines()
    assert len(lines) == 2
    for line in lines:
        json.loads(line)  # must not raise
