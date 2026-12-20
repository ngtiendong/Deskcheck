import sys

import pytest
import yaml

from deskcheck.cli import main
from deskcheck.rules import load_rules


def test_init_venue(tmp_path, monkeypatch, capsys):
    out = tmp_path / "new rules"
    monkeypatch.setattr(sys, "argv", ["deskcheck", "init-venue", "neurips2027", "--out", str(out)])
    assert main() == 0
    path = out / "neurips2027.yaml"
    text = path.read_text(encoding="utf-8")
    expected = load_rules("icml2027")
    expected.update(id="neurips2027", name="NEURIPS 2027")
    expected["sources"] = dict.fromkeys(expected["sources"], "TODO: official URL")
    for deadline in expected["deadlines"]:
        deadline["date"] = "TODO"
    assert yaml.safe_load(text) == expected
    assert text.startswith("# neurips2027 submission rules. TODO:")
    assert "# Everything from the first" in text
    for key in ("page_limit", "paper_size", "style", "required_sections"):
        assert any(line.startswith(key + ":") and line.endswith("  # TODO") for line in text.splitlines())
    output = capsys.readouterr().out
    assert str(path) in output
    assert "deskcheck paper/ --venue" in output
    assert "pytest" in output


def test_overwrite_requires_force(tmp_path, capsys):
    path = tmp_path / "aclarr2027.yaml"
    path.write_text("keep me")
    args = ["init-venue", "aclarr2027", "--out", str(tmp_path)]
    assert main(args) == 1
    assert "--force" in capsys.readouterr().err
    assert path.read_text() == "keep me"
    assert main([*args, "--force"]) == 0
    assert yaml.safe_load(path.read_text())["id"] == "aclarr2027"


@pytest.mark.parametrize("venue", ["ICML2027", "acl27", "1acl2027", "a-b2027", "../acl2027", "acl2027x"])
def test_invalid_id(tmp_path, venue, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["init-venue", venue, "--out", str(tmp_path)])
    assert exc.value.code == 2
    assert "invalid venue id" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_default_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["init-venue", "a_b2027"]) == 0
    assert (tmp_path / "a_b2027.yaml").is_file()
    rules = tmp_path / "src/deskcheck/rules"
    rules.mkdir(parents=True)
    assert main(["init-venue", "a_b2027"]) == 0
    assert (rules / "a_b2027.yaml").is_file()


def test_normal_usage(good_dir, monkeypatch):
    assert main([str(good_dir), "--offline"]) == 0
    monkeypatch.chdir(good_dir)
    assert main(["--offline"]) == 0
