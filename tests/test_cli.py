import io
import json

import pytest

from truthstream.cli import main


def test_cli_verifies_positional_text(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["Country X has banned AI systems."])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload[0]["status"] == "likely_false"
    assert payload[0]["provenance"]["status"] == "demo_or_incomplete"


def test_cli_supports_compact_and_pretty_flags(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["--compact", "The moon has a new public library."])

    assert exit_code == 0
    raw = capsys.readouterr().out.strip()
    assert "\n" not in raw
    payload = json.loads(raw)
    assert payload[0]["status"] == "insufficient_evidence"

    exit_code = main(["--pretty", "--source", "demo", "The moon has a new public library."])
    assert exit_code == 0
    raw_pretty = capsys.readouterr().out
    assert "\n" in raw_pretty


def test_cli_reads_from_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("Country X has banned AI systems.\n"))

    exit_code = main([])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload[0]["status"] == "likely_false"


def test_cli_rejects_blank_text_without_traceback(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["   "])

    assert exc_info.value.code == 2
    stderr = capsys.readouterr().err
    assert "StreamItem.text must not be empty" in stderr
    assert "Traceback" not in stderr
