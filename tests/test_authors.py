import json

from deskcheck.checks import citations
from deskcheck.checks.authors import compare, is_severe, name_key
from deskcheck.context import Context
from deskcheck.latex import load_project
from deskcheck.rules import load_rules


def wrong(bib, record):
    result = compare(bib, record)
    return result and result[0]


def test_name_forms():
    assert name_key("Smith, John")[0] == name_key("John Smith")[0] == name_key("J. Smith")[0] == "smith"
    assert name_key(r"G\"{o}del, Kurt")[0] == name_key("Kurt Gödel")[0] == "godel"
    assert name_key("Ludwig van Beethoven")[0] == "vanbeethoven"
    assert name_key("{OpenAI}") == ("openai", "")


def test_exact_and_initials():
    assert wrong("Vaswani, Ashish and Shazeer, Noam and Parmar, Niki",
                 ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar"]) == 0
    assert wrong("A. Vaswani and N. Shazeer and N. Parmar", ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar"]) == 0


def test_accents_and_order():
    assert wrong(r"Kurt G\"{o}del and Alan Turing", ["Gödel, Kurt", "A. M. Turing"]) == 0


def test_truncated_list_not_counted():
    result = compare("Devlin, Jacob and others", ["Jacob Devlin", "Ming-Wei Chang", "Kenton Lee", "Kristina Toutanova"])
    assert result is None  # fewer than two listed authors: nothing to compare
    result = compare("Devlin, Jacob and Chang, Ming-Wei and others",
                     ["Jacob Devlin", "Ming-Wei Chang", "Kenton Lee", "Kristina Toutanova"])
    assert result[0] == 0


def test_thresholds():
    record = ["A One", "B Two", "C Three", "D Four", "E Five"]
    one = "A One and B Two and C Three and D Four and X Other"
    assert compare(one, record)[0] == 1 and not is_severe(*compare(one, record)[:2])  # 1 of 5 = 20%, not more
    two = "A One and B Two and C Three and Y Else and X Other"
    w, total = compare(two, record)[:2]
    assert w == 2 and is_severe(w, total)


def test_two_wrong_of_many_is_severe():
    record = [f"Ann {chr(97 + i) * 3}son" for i in range(12)]
    bib = " and ".join(record[:10] + ["Someone Else", "Other Person"])
    w, total = compare(bib, record)[:2]
    assert w == 2 and is_severe(w, total)  # 2 of 12 is under 20%, but more than one author


def _project(tmp_path, author):
    (tmp_path / "main.tex").write_text("\\documentclass{article}\\begin{document}\\cite{a}"
                                       "\\bibliography{refs}\\end{document}")
    (tmp_path / "refs.bib").write_text("@article{a, title={One two three four}, doi={10.1/x}, author={%s}}\n" % author)
    return load_project(tmp_path)


def _fetch(seen):
    def fetch(url):
        seen.append(url)
        if url.startswith("https://api.crossref.org/works/10.1"):
            return json.dumps({"message": {"title": ["One two three four"], "author": [
                {"given": "Ann", "family": "Lee"}, {"given": "Bo", "family": "Chen"},
                {"given": "Cy", "family": "Diaz"}]}})
        return None
    return fetch


def test_check_authors_flag(tmp_path):
    seen = []
    project = _project(tmp_path, "Lee, Ann and Park, Joon and Kim, Min")
    ctx = Context(rules=load_rules("aclarr2027"), project=project, network=True, fetch=_fetch(seen),
                  check_authors=True)
    finding, = citations.run(ctx)
    assert "check the author list: it differs from Crossref" in finding.message
    assert "aclrollingreview.org/references" in finding.hint


def test_check_authors_off_makes_no_extra_request(tmp_path):
    seen = []
    ctx = Context(rules=load_rules("aclarr2027"), project=_project(tmp_path, "Lee, Ann and Park, Joon"),
                  network=True, fetch=_fetch(seen))
    assert citations.run(ctx) == []
    assert len(seen) == 1


def test_no_author_in_common_is_not_compared():
    # a different paper with a similar title, not a wrong author list
    assert compare("He, Kaiming and Zhang, Xiangyu and Ren, Shaoqing", ["Muhammad Shafiq", "Zhaoquan Gu"]) is None


def test_arr_or_rule_boundaries():
    # more than 1 author: 2 wrong is severe at any list size, 1 wrong is not by count
    assert is_severe(2, 15) and is_severe(2, 50)
    # more than 20%: 1 of 4 (25%) and 1 of 3 are severe, 1 of 5 (exactly 20%) and 1 of 10 are not
    assert is_severe(1, 4) and is_severe(1, 3)
    assert not is_severe(1, 5) and not is_severe(1, 10)
    assert not is_severe(0, 3)


def test_one_wrong_of_three_flags():
    w, total = compare("Ann Lee and Bo Chen and Cy Park", ["Ann Lee", "Bo Chen", "Cy Diaz"])[:2]
    assert (w, total) == (1, 3) and is_severe(w, total)


def test_latex_letters_and_shared_family_names():
    assert name_key(r"\AA{}str\"om, Christofer")[0] == name_key("Christofer Åström")[0] == "astrom"
    assert name_key(r"Ma{\l}gorzata {\O}stergaard")[0] == "ostergaard"
    bib = r"Guo, Yuming and Tong, Shilu and Guo, Yue-Liang Leon and \AAstr\"om, Christofer"
    record = ["Yuming Guo", "Shilu Tong", "Yue-Liang Leon Guo", "Christofer Åström"]
    assert compare(bib, record)[0] == 0
