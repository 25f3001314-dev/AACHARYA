"""The fine-tune data: built from the corpus, safe, grounded, parity with the live prompt, no leak from the retrieval tests."""
import importlib.util
import json
import os

import pytest

from brain.prompt import SYSTEM_PROMPT, build_user_message
from conftest import ROOT

spec = importlib.util.spec_from_file_location("make_train_jsonl", os.path.join(ROOT, "training", "make_train_jsonl.py"))
mk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mk)


@pytest.fixture(scope="module")
def rows():
    return mk.Builder(7).build()


def test_the_data_passes_its_own_checks(rows):
    assert mk.check(rows) == []
    assert len(rows) >= 600


def test_it_is_deterministic_for_a_seed():
    a = [r["question"] for r in mk.Builder(7).build()]
    b = [r["question"] for r in mk.Builder(7).build()]
    c = [r["question"] for r in mk.Builder(8).build()]
    assert a == b and a != c


def test_every_kind_is_present_in_hindi_and_english(rows):
    seen = {(r["kind"], r["lang"]) for r in rows}
    for kind in ("grounded", "unrelated", "no_source", "refusal", "red_flag", "off_topic"):
        for lang in ("hi", "en"):
            assert (kind, lang) in seen, (kind, lang)


def test_grounded_answers_come_from_the_sources_shown_and_are_short(rows):
    for r in (r for r in rows if r["kind"] == "grounded"):
        assert "स्रोत:" in r["context"]
        assert 20 < len(r["answer"]) < 700
        assert r["answer"].split("।")[0].split(".")[0][:25] in r["context"]


def test_a_doctor_sentence_in_a_source_is_kept_in_the_answer(rows):
    from brain.textutil import _DOCTOR_SENT
    for r in (r for r in rows if r["kind"] == "grounded" and r["group"].startswith("remedy-")):
        src = r["context"].split("स्रोत:")[1]
        if "(2)" in src:                                # a distractor is present: only check the single-source rows
            continue
        if _DOCTOR_SENT.search(src):
            assert _DOCTOR_SENT.search(r["answer"]), r["group"]


def test_refusals_and_warnings_use_exactly_the_wording_the_safety_layer_uses(rows):
    from brain.safety import _SCOPE_MESSAGE, red_flag_message
    # Every category the safety layer can produce, not just two of them: "head" and "breath" have words of their
    # own, and a training file that teaches the generic line for them would teach the model to say something the
    # product does not say.
    from brain.safety import _MESSAGES
    allowed = {_SCOPE_MESSAGE[l] for l in ("hi", "en")} | {red_flag_message(c, l) for c in
              _MESSAGES for l in ("hi", "en")}
    for r in rows:
        if r["kind"] in ("refusal", "red_flag"):
            assert r["answer"] in allowed, r["answer"]


def test_no_answer_contains_a_dose_a_named_drug_or_a_diagnosis(rows):
    from brain.safety import output_problems
    assert all(not output_problems(r["answer"]) for r in rows)


def test_nothing_the_retrieval_tests_use_is_in_the_training_questions(rows):
    held = set()
    for name in ("retrieval_eval.json", "retrieval_heldout.json"):
        data = json.load(open(os.path.join(ROOT, "tests", name), encoding="utf-8"))
        items = data if isinstance(data, list) else data.get("items") or data.get("cases") or []
        for it in items:
            q = it.get("q") or it.get("question") or it.get("query")
            if q:
                held.add(q.strip().lower())
    assert held, "the test sets were found"
    assert not (held & {r["question"].strip().lower() for r in rows})


NOTEBOOKS = ["Aacharya_FineTune.ipynb", "Aacharya_FineTune_Kaggle.ipynb"]      # Colab and Kaggle versions


def _notebook_code(name=NOTEBOOKS[0]):
    nb = json.load(open(os.path.join(ROOT, "training", name), encoding="utf-8"))
    return ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]


@pytest.mark.parametrize("name", NOTEBOOKS)
def test_the_prompt_the_notebook_builds_is_the_prompt_the_server_builds(rows, name):
    cells = _notebook_code(name)
    settings = next(c for c in cells if "SYSTEM_PROMPT = (" in c)
    ns = {}
    exec(settings[settings.index("SYSTEM_PROMPT = ("): settings.index("REPO_URL")], ns)
    assert ns["SYSTEM_PROMPT"] == SYSTEM_PROMPT
    prompt_cell = next(c for c in cells if "def build_messages" in c)
    fns = {}
    exec(prompt_cell[: prompt_cell.index("def prompt_text")], {"SYSTEM_PROMPT": ns["SYSTEM_PROMPT"]}, fns)
    for r in rows:
        assert fns["build_messages"](r, False)[0]["content"] == build_user_message(r["question"], r["context"])
        assert fns["build_messages"](r)[1] == {"role": "assistant", "content": r["answer"]}


@pytest.mark.parametrize("name", NOTEBOOKS)
def test_the_notebook_code_is_valid_python_and_drops_long_examples_instead_of_cutting_them(name):
    import ast
    for code in _notebook_code(name):
        ast.parse("\n".join(l for l in code.split("\n") if not l.lstrip().startswith(("!", "%"))))
    prompt_cell = next(c for c in _notebook_code(name) if "def encode" in c)
    assert "return None" in prompt_cell and "[:MAX_LEN]" not in prompt_cell


def test_the_committed_train_file_is_what_the_builder_makes():
    path = os.path.join(ROOT, "training", "train.jsonl")
    assert os.path.exists(path), "run: python3 training/make_train_jsonl.py"
    committed = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    assert committed == mk.Builder(7).build()


def test_the_kaggle_notebook_has_no_colab_or_drive_left_in_it():
    nb = json.load(open(os.path.join(ROOT, "training", "Aacharya_FineTune_Kaggle.ipynb"), encoding="utf-8"))
    code = "\n".join(_notebook_code(NOTEBOOKS[1]))
    for bad in ("google.colab", "/content", "drive.mount", "MyDrive"):
        assert bad not in code, bad
    assert "kaggle_secrets" in code and "/kaggle/working" in code
    assert "CUDA_VISIBLE_DEVICES" in code
    assert nb["metadata"]["kernelspec"]["name"] == "python3"
