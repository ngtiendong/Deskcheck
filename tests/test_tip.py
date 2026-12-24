from types import SimpleNamespace

from deskcheck import cli


def _report(errors):
    return SimpleNamespace(count=lambda sev: errors if sev == "error" else 0)


def test_tip_only_for_people_and_clean_papers(monkeypatch):
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("DESKCHECK_NO_TIP", raising=False)
    args = SimpleNamespace(no_tip=False)
    assert cli.show_tip(_report(0), args, interactive=True)
    assert not cli.show_tip(_report(1), args, interactive=True)       # errors to fix first
    assert not cli.show_tip(_report(0), args, interactive=False)      # piped or captured by an agent
    assert not cli.show_tip(_report(0), SimpleNamespace(no_tip=True), interactive=True)
    monkeypatch.setenv("CI", "true")
    assert not cli.show_tip(_report(0), args, interactive=True)


def test_tip_not_in_machine_formats(tmp_path, capsys):
    (tmp_path / "main.tex").write_text("\\documentclass{article}\\begin{document}x\\end{document}")
    cli.main([str(tmp_path), "--offline", "--format", "json"])
    assert "a star on GitHub" not in capsys.readouterr().out


def test_output_identical_with_and_without_tip(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("CI", raising=False)
    (tmp_path / "main.tex").write_text("\\documentclass{article}\\begin{document}x\\end{document}")
    for fmt in ("text", "json", "github", "sarif"):
        outs = []
        for extra in ([], ["--no-tip"]):
            code = cli.main([str(tmp_path), "--offline", "--no-color", "--format", fmt, *extra])
            outs.append((code, capsys.readouterr().out))
        assert outs[0] == outs[1], fmt  # captured output is not a terminal, so no note either way
