"""The web app with Streamlit's AppTest and fake agents (no network, no key)."""
import json
import os

import pytest
from app_helpers import BANNED, all_text, app, copy_earlier_run, make_run, make_v2_run
from helpers import GEMINI_KIT
from test_graph import BAD_ADVOCATE, BAD_JUDGE

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
from tribunal.config import roster


@pytest.fixture(autouse=True)
def _clean_env():
    saved = os.environ.get("TRIBUNAL_RUNS_DIR")
    yield
    if saved is None:
        os.environ.pop("TRIBUNAL_RUNS_DIR", None)
    else:
        os.environ["TRIBUNAL_RUNS_DIR"] = saved


# --- the Trials page -------------------------------------------------------------------------------

def test_the_trials_page_renders_a_demo_run_with_all_4_advocates_and_3_judges(tmp_path):
    store = make_run(tmp_path)
    at = app(tmp_path).run()
    assert not at.exception
    text = all_text(at)
    assert [t.value for t in at.title] == ["Trials"]
    for name in ("Jon Snow", "Tyrion Lannister", "Daenerys Targaryen", "Grey Worm"):
        assert f"#### {name}" in text
    for slug in ADVOCATE_SLUGS:
        assert f"MARK-{slug.upper()}" in text  # each advocate's position
    for name in ("Judge A", "Judge B", "Judge C"):
        assert name in text
    assert text.count("**Verdict: ") == 3 and text.count("**Main principle.**") == 3
    assert text.count("**Strongest objection.**") == 3 and text.count("The four arguments were shown to this judge") == 3
    assert text.count("**Argument 1.**") == 4 and text.count("**Argument 3.**") == 4  # the full advocate output
    assert text.count("**Closing.**") == 4 and text.count("**Strongest counterpoint.**") == 4
    assert "### Defense" in text and "### Prosecution" in text
    assert text.index("### Defense") < text.index("#### Jon Snow") < text.index("#### Tyrion Lannister") < text.index("### Prosecution")
    assert text.index("### Prosecution") < text.index("#### Daenerys Targaryen") < text.index("#### Grey Worm")
    assert store.run_id in text and "gemini-3.8-flash" in text and "20261223" in text


def test_the_run_info_shows_date_model_seed_thinking_levels_status_and_time(tmp_path):
    make_run(tmp_path, seed=777)
    text = all_text(app(tmp_path).run())
    for label in ("**Date**", "**Model**", "**Seed**", "**Thinking level**", "**Status**", "**Total time**", "**Version**"):
        assert label in text
    assert "advocates: high" in text and "judges: low" in text and "**Status**  \nok" in text
    assert "777" in text and ("**Total time**  \n0 s" in text or " s" in text)


def test_the_judges_are_shown_apart_in_a_fixed_order_with_the_argument_order_each_saw(tmp_path):
    store = make_run(tmp_path)
    at = app(tmp_path).run()
    text = all_text(at)
    a, b, c = (text.index(f"#### Judge {x}") for x in "ABC")
    assert a < b < c
    assert "never merged into one answer" in text and "Each judge ruled alone" in text
    for slug in JUDGE_SLUGS:
        order = store.agent(slug)["argument_order"]
        names = {"jon_snow": "Jon Snow", "tyrion": "Tyrion Lannister", "daenerys": "Daenerys Targaryen", "grey_worm": "Grey Worm"}
        expected = ", ".join(f"{i}. {names[s]}" for i, s in enumerate(order, 1))
        assert expected in text
    # the three judges sit in three separate columns, one each
    from app_helpers import all_text as text_of

    judge_columns = [c for c in at.columns if "#### Judge" in text_of_block(c)]
    assert len(judge_columns) == 3
    assert [text_of_block(c).count("#### Judge") for c in judge_columns] == [1, 1, 1]
    assert [next(x for x in "ABC" if f"#### Judge {x}" in text_of_block(c)) for c in judge_columns] == ["A", "B", "C"]


def text_of_block(block) -> str:
    parts = []

    def walk(node):
        for el in getattr(node, "children", {}).values():
            for attr in ("value", "body", "label"):
                v = getattr(el, attr, None)
                if isinstance(v, str):
                    parts.append(v)
                    break
            walk(el)

    walk(block)
    return "\n".join(parts)


def test_the_cards_never_move_with_what_the_judges_ruled(tmp_path):
    """Judges who ruled differently, in every pattern: the cards stay A, B, C, and look alike."""
    import itertools

    from helpers import Router

    from app_helpers import fake_factory
    from tribunal.graph import run_trial

    base = Router(GEMINI_KIT).judge
    for n, verdicts in enumerate(itertools.product(["JUSTIFIED", "NOT JUSTIFIED"], repeat=3)):
        if len(set(verdicts)) == 1 and n not in (0, 7):
            continue
        script = {j: [{**base, "verdict": v, "main_principle": f"MARK-{j.upper()} principle."}]
                  for j, v in zip(JUDGE_SLUGS, verdicts)}
        d = tmp_path / f"v{n}"
        run_trial(seed=n + 1, factory=fake_factory(Router(GEMINI_KIT, script=script)), runs_dir=d)
        text = all_text(app(d).run())
        at_ = [text.index(f"#### Judge {x}") for x in "ABC"]
        assert at_ == sorted(at_)
        for j, v in zip(JUDGE_SLUGS, verdicts):
            block = text[text.index(f"MARK-{j.upper()}") - 200: text.index(f"MARK-{j.upper()}")]
            assert f"**Verdict: {v}**" in block
        assert not BANNED.search(text)


def test_the_page_has_no_tally_majority_or_combined_verdict(tmp_path):
    make_run(tmp_path)
    at = app(tmp_path).run()
    text = all_text(at)
    assert not BANNED.search(text), BANNED.search(text)
    assert not at.metric and not [e for e in at.main if getattr(e, "type", "") in ("plotly_chart", "vega_lite_chart", "bar_chart", "line_chart", "area_chart")]


def test_a_failed_run_is_shown_clearly_with_the_reason(tmp_path):
    make_run(tmp_path, script={"tyrion": [BAD_ADVOCATE] * 3})
    at = app(tmp_path).run()
    assert not at.exception
    assert any("This trial failed" in e.value and "tyrion" in e.value for e in at.error)
    text = all_text(at)
    assert "This advocate failed" in text and "This judge did not run" in text
    assert "#### Jon Snow" in text and "**Position.**" in text  # the advocates that finished are still shown
    assert not BANNED.search(text)


def test_a_partial_run_is_shown_with_the_rulings_that_exist(tmp_path):
    make_run(tmp_path, script={"judge_b_mill": [BAD_JUDGE] * 3})
    at = app(tmp_path).run()
    assert not at.exception
    assert any("partial" in w.value for w in at.warning)
    text = all_text(at)
    assert text.count("**Verdict: ") == 2 and "This judge failed" in text
    assert text.index("#### Judge A") < text.index("#### Judge B") < text.index("#### Judge C")


def test_an_unfinished_run_says_how_to_continue_it(tmp_path):
    store = make_run(tmp_path)
    d = json.loads(store.path.read_text(encoding="utf-8"))
    d["status"] = "running"
    del d["agents"]["judge_c_arendt"]
    store.path.write_text(json.dumps(d), encoding="utf-8")
    at = app(tmp_path).run()
    assert not at.exception and any("--resume" in i.value for i in at.info)


def test_an_unreadable_run_file_does_not_crash_the_page(tmp_path):
    make_run(tmp_path)
    (tmp_path / "20260101T000000Z_deadbeef.json").write_text("{not json", encoding="utf-8")
    at = app(tmp_path).run()
    assert not at.exception
    at.selectbox[0].select("deadbeef").run()
    assert not at.exception and any("could not be read" in e.value for e in at.error)


def test_no_runs_gives_a_friendly_empty_state(tmp_path):
    at = app(tmp_path).run()
    assert not at.exception and any("no saved trials" in i.value for i in at.info)


def test_demo_runs_come_first_and_hosted_runs_say_they_are_temporary(tmp_path):
    demo = make_run(tmp_path, seed=1)
    hosted = make_run(tmp_path, seed=2, source="app")  # newer, but made by the hosted app
    at = app(tmp_path).run()
    options = list(at.selectbox[0].options)
    assert options[0].startswith("Demo") and demo.run_id in options[0]
    assert options[1].startswith("Hosted app") and hosted.run_id in options[1]
    assert at.selectbox[0].value == demo.run_id
    assert "Runs made on the hosted app" not in all_text(at)  # a demo run carries no such notice
    at.selectbox[0].select(hosted.run_id).run()
    assert "Runs made on the hosted app are temporary" in all_text(at)


def three_kinds(folder):
    """v2 first and v1 last in time, so the order on the page cannot come from the dates alone."""
    earlier = copy_earlier_run(folder)
    v1 = make_run(folder, seed=1).run_id
    v2 = make_v2_run(folder).run_id
    return v1, v2, earlier


def test_demo_runs_are_ordered_v1_then_v2_then_the_earlier_runs_and_each_has_its_label(tmp_path):
    v1, v2, earlier = three_kinds(tmp_path)
    hosted = make_v2_run(tmp_path, source="app").run_id
    at = app(tmp_path).run()
    options = list(at.selectbox[0].options)
    assert [next(i for i in (v1, v2, earlier, hosted) if i in o) for o in options] == [v1, v2, earlier, hosted]
    assert "Demo · v1 · " in options[0] and "Demo · v2 · " in options[1] and "Hosted app · v2 · " in options[3]
    assert "Demo · earlier v1 run, thinking high · " in options[2]


def test_the_version_filter_shows_only_that_version(tmp_path):
    v1, v2, earlier = three_kinds(tmp_path)
    at = app(tmp_path).run()
    assert len(at.selectbox[0].options) == 3
    for wanted, run_id, label in (("v1", v1, "v1"), ("v2", v2, "v2"), ("earlier", earlier, "earlier v1 run, thinking high")):
        at = at.radio(key="version_filter").set_value(wanted).run()
        assert not at.exception
        [option] = at.selectbox[0].options
        assert run_id in option and at.selectbox[0].value == run_id
        text = all_text(at)
        assert f"**Version**  \n{label}" in text and not BANNED.search(text)
    assert len(at.radio(key="version_filter").set_value("all").run().selectbox[0].options) == 3


def test_a_filter_with_no_runs_says_so(tmp_path):
    make_run(tmp_path)
    at = app(tmp_path).run()
    at = at.radio(key="version_filter").set_value("v2").run()
    assert not at.exception and any("no saved trials of this version" in i.value for i in at.info) and not at.selectbox


def test_every_card_names_its_model_in_every_kind_of_run(tmp_path):
    v1, v2, earlier = three_kinds(tmp_path)
    at = app(tmp_path).run()
    for run_id in (v1, v2, earlier):
        at = at.selectbox[0].select(run_id).run()
        cards = [text_of_block(c) for c in at.columns if "#### " in text_of_block(c)]
        assert len(cards) == 7 and all(c.count("Played by ") == 1 for c in cards)
        names = [next(l for l in c.splitlines() if l.startswith("Played by ")) for c in cards]
        if run_id == v2:
            assert names == [f"Played by openrouter / {s['model']}" for s in roster("v2").values()] and len(set(names)) == 7
        else:
            assert set(names) == {"Played by gemini / gemini-3.8-flash"}


def test_the_about_page_explains_the_two_versions_with_the_v2_roster(tmp_path):
    from tribunal.ui.common import FAMILIES

    at = app(tmp_path).run().switch_page("app_pages/about.py").run()
    text, table = all_text(at), at.table[0].value
    assert list(table.columns) == ["Seat", "Model", "Family"]
    assert list(table["Model"]) == [s["model"] for s in roster("v2").values()]
    assert len(set(table["Family"])) == 7 and set(table["Family"]) <= set(FAMILIES.values())
    for same in ("the charge sheet", "the profiles", "the sequence", "the output formats", "the reasoning setting (`medium`)"):
        assert same in text


def test_the_fr10_words_are_found_but_not_inside_other_words():
    for bad in ("the tally", "Tally: 2", "a tallied result", "2-1 for Jon", "majority", "two of three judges", "combined verdict"):
        assert BANNED.search(bad), bad
    for fine in ("she acted brutally", "it is totally unclear", "a mentally hard choice"):
        assert not BANNED.search(fine), fine


def strings(node) -> list[str]:
    """Every sentence an agent wrote (not the short tags and verdict words)."""
    if isinstance(node, str):
        return [node] if len(node) > 20 else []
    return [s for child in (node.values() if isinstance(node, dict) else node) for s in strings(child)]


def test_the_repos_own_runs_render_and_say_no_tally():
    """The real demo runs, with real model names and real rulings."""
    from app_helpers import ROOT

    at = app(ROOT / "runs").run()
    kinds = [o.split(" · ")[1] for o in at.selectbox[0].options]
    assert kinds == ["v1", "v2"] + ["earlier v1 run, thinking high"] * 2
    for i in range(4):
        at = at.selectbox[0].select_index(i).run()
        assert not at.exception
        page, run_id = all_text(at), at.selectbox[0].value
        [path] = (ROOT / "runs").glob(f"*_{run_id}.json")
        said = sorted((s for e in json.loads(path.read_text(encoding="utf-8"))["agents"].values()
                       for s in strings(e["output"])), key=len, reverse=True)
        assert len(said) > 50 and all(s in page for s in said)
        for sentence in said:  # an advocate may say "consensus"; the app around it may not
            page = page.replace(sentence, "")
        assert not BANNED.search(page), BANNED.search(page)


def test_the_run_json_can_be_downloaded(tmp_path):
    store = make_run(tmp_path)
    at = app(tmp_path).run()
    button = [e for e in at.main if getattr(e, "type", "") == "download_button"] or list(at.get("download_button"))
    assert button, "there is no download button"
    assert "Download this run" in button[0].proto.label


# --- the Case file and About pages, and every page against the FR10 words -----------------------------------

PAGES = ["app_pages/trials.py", "app_pages/run_trial.py", "app_pages/case_file.py", "app_pages/about.py"]


def test_the_case_file_shows_the_charge_sheet_and_all_seven_profiles_verbatim(tmp_path):
    from tribunal.assets import load_all

    a = load_all()
    at = app(tmp_path).run().switch_page("app_pages/case_file.py").run()
    assert not at.exception
    text = all_text(at)
    cs = a.charge_sheet
    for fid, fact in cs.facts.items():
        assert f"**{fid}** {fact}" in text
    for qid, q in cs.questions.items():
        assert f"**{qid}** {q}" in text
    for rid, rule in cs.rules.items():
        assert f"**{rid}** {rule}" in text
    assert f"**Not allowed as evidence** {cs.not_allowed}" in text and cs.note_to_judges in text
    assert [t.label for t in at.tabs] == ["Charge sheet", "Jon Snow", "Tyrion Lannister", "Daenerys Targaryen",
                                          "Grey Worm", "Judge A — Duty and Right", "Judge B — Harm and Liberty",
                                          "Judge C — Power and Responsibility"]
    for adv in a.advocates.values():
        for label, body in adv.fields.items():
            assert f"**{label}** {body}" in text, (adv.name, label)
    for j in a.judges.values():
        for label, body in j.fields.items():
            assert f"**{label}** {body}" in text, (j.name, label)
        for q in j.questions:
            assert q in text
        for book, takes in j.books:
            assert book in text and takes in text


def test_the_about_page_has_the_pipeline_the_rules_and_the_audit_trail_links(tmp_path):
    at = app(tmp_path).run().switch_page("app_pages/about.py").run()
    assert not at.exception
    text = all_text(at)
    assert len(at.get("graphviz_chart")) == 1
    for phrase in ("never merged", "isolated", "Judges do not impersonate thinkers", "what he knew at that moment",
                   "agreed facts"):
        assert phrase in text
    base = "https://github.com/Anmolrana02/Tribunal"
    for path in ("blob/main/docs/AUDIT_LOG.md", "tree/main/docs/plans", "tree/main/runs", "tree/main/eval/runs",
                 "blob/main/eval/results/summary.md", "blob/main/docs/REQUIREMENTS_TRACE.md", "blob/main/SPEC.md"):
        assert f"{base}/{path}" in text
    assert not BANNED.search(text)


def test_the_pipeline_diagram_gives_each_judge_its_own_ruling_and_never_joins_them():
    from tribunal.ui.about import PIPELINE

    edges = [line.strip() for line in PIPELINE.splitlines() if "->" in line]
    flat = " ".join(edges)
    assert "a -> ra" in flat and "b -> rb" in flat and "c -> rc" in flat
    for ruling in ("ra", "rb", "rc"):
        assert f"{ruling} ->" not in flat  # no ruling flows into anything
    assert flat.count("args ->") >= 1 and "jon -> args" in flat and "gw -> args" in flat


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_with_and_without_saved_runs_and_says_no_tally(tmp_path, page, monkeypatch):
    monkeypatch.setenv("ACCESS_CODE", "x" * 12)
    empty = tmp_path / "empty"
    empty.mkdir()
    at = app(empty).run().switch_page(page).run()
    assert not at.exception, page
    assert not BANNED.search(all_text(at))
    full = tmp_path / "full"
    make_run(full)
    make_run(full, script={"judge_b_mill": [BAD_JUDGE] * 3}, seed=2)
    make_run(full, script={"tyrion": [BAD_ADVOCATE] * 3}, seed=3, source="app")
    make_v2_run(full)
    copy_earlier_run(full)
    at = app(full).run().switch_page(page).run()
    assert not at.exception, page
    assert not BANNED.search(all_text(at))
    assert not at.metric and not at.get("bar_chart") and not at.get("line_chart") and not at.get("plotly_chart")


def test_the_navigation_has_the_four_pages_and_the_case_id_in_the_sidebar(tmp_path):
    at = app(tmp_path).run()
    assert "Case TRB-JS-001" in all_text(at)
    import re
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")
    assert re.findall(r'st\.Page\("([^"]+)"', src) == PAGES
    for page in PAGES:
        assert (Path(__file__).resolve().parents[1] / page).is_file()
