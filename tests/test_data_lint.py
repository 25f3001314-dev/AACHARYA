"""Lint over every piece of static text the assistant can speak. It exists because a harmless-looking word ("चिकनी",
smooth) once matched the vegetarian filter and silently deleted a question for vegetarian users."""
import json
import os
import re

import pytest

from brain.content import Content, load_passages
from brain.phrases import P
from brain.safety import has_nonveg, output_problems
from conftest import DATA, make_settings

DIET_QUESTION = {"onb_ask_diet", "onb_diet_retry"}          # asks "vegetarian or non-vegetarian?", so it has to say the word; the safety agent exempts it
SETTINGS = make_settings()
CONTENT = Content(SETTINGS.data_dir)
PASSAGES = load_passages(SETTINGS, CONTENT)


def _walk(obj, path=""):
    """Yield (path, string) for every string inside nested dicts and lists."""
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk(v, f"{path}/{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk(v, f"{path}[{i}]")


def _spoken_strings(obj, path):
    skip = {"id", "keyed", "dosha", "type", "license", "verified", "locator", "work", "triggers", "level", "category"}
    for p, s in _walk(obj, path):
        leaf = p.rsplit("/", 1)[-1].split("[")[0]
        if leaf not in skip and "triggers" not in p:
            yield p, s


# ---------------------------------------------------------------- symptom flows
@pytest.mark.parametrize("fid", sorted(CONTENT.flows))
def test_flow_is_consistent(fid):
    f = CONTENT.flows[fid]
    cause_ids = {c["id"] for c in f["causes"]}
    assert f["triggers"], "a flow needs trigger words"
    assert f["red_flags"], "every flow asks about warning signs"
    assert f["duration_alert_days"] > 0
    for rf in f["red_flags"]:
        assert rf["level"] in ("emergency", "soon")
        assert rf["q"]["hi"].strip() and rf["q"]["en"].strip()
    assert len(f["questions"]) >= 3
    for q in f["questions"]:
        assert q["q"]["hi"].strip() and q["q"]["en"].strip()
        for side in ("yes", "no"):
            for cause, w in q.get(side, {}).items():
                assert cause in cause_ids, f"{fid}: question {q['id']} points at unknown cause {cause}"
                assert isinstance(w, (int, float))
    for c in f["causes"]:
        for lang in ("hi", "en"):
            assert c["remedies"][lang], f"{fid}/{c['id']}: no {lang} remedies"
            assert c["name"][lang].strip() and c["why"][lang].strip()
        for y in c.get("yoga", []):
            assert y in CONTENT.yoga, f"{fid}/{c['id']}: unknown yoga practice {y}"
    assert f["see_doctor_if"]["hi"] and f["see_doctor_if"]["en"]


def test_there_are_thirteen_flows():
    assert len(CONTENT.flows) == 13


@pytest.mark.parametrize("fid", sorted(CONTENT.flows))
def test_flow_text_is_safe(fid):
    for path, s in _spoken_strings(CONTENT.flows[fid], fid):
        assert not output_problems(s), f"{path}: states a dose or a diagnosis: {s}"
        assert not has_nonveg(s), f"{path}: mentions meat, fish or egg, which a vegetarian must not hear: {s}"


# ---------------------------------------------------------------- yoga and prakriti
def test_yoga_practices():
    assert len(CONTENT.yoga) >= 13
    for yid, y in CONTENT.yoga.items():
        for path, s in _spoken_strings(y, yid):
            assert not output_problems(s), f"{path}: {s}"
            assert not has_nonveg(s), f"{path}: {s}"
        assert y.get("steps"), f"{yid}: no steps"
        assert y.get("verified") in (False, None), "nothing may claim to be verified by doctors"


def test_prakriti_questionnaire_text_is_safe():
    data = CONTENT.questionnaire
    assert len(data["items"]) == 62
    ids = [i["id"] for i in data["items"]]
    assert len(ids) == len(set(ids))
    per = {"vata": 0, "pitta": 0, "kapha": 0}
    for it in data["items"]:
        per[it["dosha"]] += 1
        assert it["hi"].strip() and it["en"].strip()
        assert it["keyed"] in ("yes", "no")
        assert it["points"] > 0
        for lang in ("hi", "en"):
            assert not has_nonveg(it[lang]), f"{it['id']}: the vegetarian filter would delete this question: {it[lang]}"
            assert not output_problems(it[lang])
    assert per == {"vata": 23, "pitta": 16, "kapha": 23}


def test_prakriti_labels_are_complete():
    labels = CONTENT.prakriti_labels
    assert set(labels) == {"vata", "pitta", "kapha", "vata-pitta", "pitta-kapha", "vata-kapha", "tridosha"}
    for key, info in labels.items():
        for lang in ("hi", "en"):
            assert info["do"][lang], f"{key}: no suggestions in {lang}"
            for s in info["do"][lang]:
                assert not output_problems(s) and not has_nonveg(s), f"{key}: {s}"


# ---------------------------------------------------------------- fixed sentences
def test_every_phrase_exists_in_hindi_and_english_with_the_same_placeholders():
    for key, v in P.items():
        assert v.get("hi", "").strip() and v.get("en", "").strip(), f"phrase {key} lacks a language"
        assert sorted(re.findall(r"\{(\w+)\}", v["hi"])) == sorted(re.findall(r"\{(\w+)\}", v["en"])), f"phrase {key}: placeholders differ"
        for lang in ("hi", "en"):
            if key not in DIET_QUESTION:
                assert not has_nonveg(v[lang]), f"phrase {key}/{lang}: {v[lang]}"
            assert not output_problems(v[lang]), f"phrase {key}/{lang}: {v[lang]}"


# ---------------------------------------------------------------- corpus
def test_corpus_passages():
    ids = [p.id for p in PASSAGES]
    assert len(ids) == len(set(ids)), "duplicate passage ids"
    assert len(PASSAGES) >= 100
    classical = {"Charaka Samhita", "Sushruta Samhita", "Ashtanga Hridaya"}
    for p in PASSAGES:
        assert p.text.strip() and p.text_hi.strip(), f"{p.id}: needs English and Hindi text"
        assert p.work.strip() and p.license.strip(), f"{p.id}: needs a work and a licence"
        assert p.verified is False, f"{p.id}: nothing in this corpus is claimed to be verified"
        assert p.kind in ("summary", "quote", "yoga", "remedy", "safety"), p.id
        assert p.tags == [t.lower() for t in p.tags], f"{p.id}: tags are lower case"
        for lang_text in (p.text, p.text_hi):
            assert not output_problems(lang_text), f"{p.id}: {lang_text}"
        if p.work in classical:
            assert p.locator.strip(), f"{p.id}: a classical source needs a locator"
            assert p.kind != "quote", f"{p.id}: passages are summaries, not verbatim quotes"


def test_every_passage_can_be_found_by_its_own_keywords():
    """Retrieval treats keywords and tags as the passage's handles; a passage without any can never be anchored."""
    for p in PASSAGES:
        assert p.keywords or p.tags, f"{p.id}: no keywords or tags"


def test_nonveg_passages_are_tagged_so_the_diet_filter_can_drop_them():
    for p in PASSAGES:
        if has_nonveg(p.text) or has_nonveg(p.text_hi):
            assert "nonveg" in p.tags, f"{p.id} mentions meat/fish/egg but is not tagged nonveg"


def test_data_files_are_valid_json():
    for name in ("symptom_flows.json", "yoga.json", "prakriti_info.json", "prakriti_questionnaire.json"):
        with open(os.path.join(DATA, name), encoding="utf-8") as fh:
            json.load(fh)


# ---------------------------------------------------------------- human-written evaluation set
def test_real_life_evaluation_questions_are_complete():
    path = os.path.join(os.path.dirname(__file__), "real_life_questions.json")
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh)
    assert [row["id"] for row in rows] == list(range(1, 101))
    assert len({row["question"] for row in rows}) == 100
    assert all(row["question"].strip() and row["category"].strip() for row in rows)
    counts = {}
    for row in rows:
        counts[row["category"]] = counts.get(row["category"], 0) + 1
    assert counts == {"daily": 15, "prakriti": 15, "digestion": 15, "sleep_stress": 10, "skin_hair": 10,
                      "diet": 10, "panchakarma": 10, "womens_mens": 8, "critical": 7}
