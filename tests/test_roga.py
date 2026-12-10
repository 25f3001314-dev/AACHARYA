"""
The third source: disease-level Charaka (brain/roga.py, brain/agents/roga_agent.py).

What these tests hold in place:

  * the five diseases load, and every field carries the verses it was written from;
  * an illness called by its name is answered by this layer, and a complaint in ordinary words is not;
  * no answer from this layer ever carries a dose, a formulation or a cure claim;
  * every answer names its chapter and says the translation behind it is unchecked;
  * a verse is only read out when we actually hold that chapter, and never to somebody whose diet rules it out;
  * none of it fires inside a running symptom or prakriti flow, and none of it outranks a safety decision.
"""
import os
import re

import pytest

from brain.roga import ORDER, RogaBook, RogaSource, load_roga
from brain.safety import has_overclaim, output_problems
from conftest import DATA, NOW, onboard

DISEASES = ("prameha", "tamaka_shvasa", "sandhigata_vata", "grahani", "anidra")
# A dose, a quantity or a formulation must never reach a person from this layer, whatever Charaka's own verses say.
# A number next to a unit, or a classical measure by name. Not a bare "gram": Charaka's green gram and black gram are
# pulses, and a word list that cannot tell those from a weight is a test nobody will trust.
DOSE_PATTERNS = (
    r"[\d०-९]+\s*(?:ग्राम|मिलीग्राम|मिलीलीटर|मिली|चम्मच|तोला|माशा|रत्ती|पल|grams?|mg|ml|g\b|tolas?|palas?|"
    r"mashas?|teaspoons?|tsp|tbsp)",
    r"(?:तोला|माशा|रत्ती|खुराक|मात्रा में लें|dose of|in the dose of|dosage)",
)


def dose_words_in(text: str):
    return [m.group(0) for p in DOSE_PATTERNS for m in re.finditer(p, text, re.IGNORECASE)]


@pytest.fixture(scope="module")
def book():
    return RogaBook(load_roga(DATA))


@pytest.fixture(scope="module")
def source():
    return RogaSource(DATA)


# ---------------------------------------------------------------- the data itself
def test_all_five_diseases_load(book):
    assert len(book) == 5
    assert sorted(r.id for r in book.diseases) == sorted(DISEASES)


@pytest.mark.parametrize("rid", DISEASES)
def test_every_field_is_present_in_both_languages(book, rid):
    r = book.get(rid)
    for key in ORDER + ("why",):
        a = r.aspect(key)
        assert a, f"{rid} has no {key}"
        assert a.hi.strip() and a.en.strip(), f"{rid}.{key} is missing a language"


@pytest.mark.parametrize("rid", DISEASES)
def test_every_field_records_the_verses_it_came_from(book, source, rid):
    """A sentence Aacharya speaks about an illness must be traceable to a verse we actually hold. This is the whole
    reason the chapters are kept in the repository."""
    r = book.get(rid)
    for key in ORDER + ("why",):
        a = r.aspect(key)
        if key == "doctor":
            continue            # modern warning signs, written here; Charaka's prognosis is cited inside the text
        assert a.verses, f"{rid}.{key} cites no verse"
        held = source.verses_for(a, limit=0)
        assert held, f"{rid}.{key} cites verses we do not hold: {a.verses}"


@pytest.mark.parametrize("rid", DISEASES)
def test_no_dose_and_no_cure_claim_anywhere_in_the_data(book, rid):
    r = book.get(rid)
    for key in ORDER + ("why",):
        a = r.aspect(key)
        for text in (a.hi, a.en):
            assert not dose_words_in(text), f"{rid}.{key} names a quantity: {dose_words_in(text)}"
            assert not has_overclaim(text), f"{rid}.{key} overclaims"
            assert not output_problems(text), f"{rid}.{key} trips the output check"


@pytest.mark.parametrize("rid", DISEASES)
def test_every_disease_tells_the_person_when_to_see_a_doctor(book, rid):
    doc = book.get(rid).aspect("doctor")
    assert any(w in doc.hi for w in ("डॉक्टर", "वैद्य", "अस्पताल", "112"))
    assert any(w in doc.en.lower() for w in ("doctor", "vaidya", "hospital", "112"))


@pytest.mark.parametrize("rid", DISEASES)
def test_every_disease_names_its_chapter(book, rid):
    r = book.get(rid)
    assert r.chapter_refs("hi") and r.chapter_refs("en")
    for c in r.chapters:
        assert os.path.exists(os.path.join(DATA, "roga", "source", f"charaka_{c['key']}.json"))


def test_the_source_folder_states_its_provenance():
    """The licence situation is unusual enough that it has to be written down next to the data, not only in a report."""
    text = open(os.path.join(DATA, "roga", "source", "SOURCE.md"), encoding="utf-8").read()
    for needed in ("no licence", "wisdomlib", "1949", "not checked", "gita/Datasets"):
        assert needed.lower() in text.lower()


def test_source_chapters_are_unmodified_json_with_provenance(source):
    for key in ("ci6", "ci15", "ci17", "ci28", "su21", "ni4"):
        data = source.chapter(key)
        assert data and data["verses"]
        assert data["verified_against_print"] is False
        assert "wisdomlib" in data["obtained_from"]


# ---------------------------------------------------------------- recognition
@pytest.mark.parametrize("text,rid", [
    ("मुझे प्रमेह है", "prameha"),
    ("शुगर में क्या खाऊँ", "prameha"),
    ("diabetes mein kya khana chahiye", "prameha"),
    ("तमक श्वास के लक्षण", "tamaka_shvasa"),
    ("दमा क्यों होता है", "tamaka_shvasa"),
    ("सन्धिगत वात में क्या परहेज", "sandhigata_vata"),
    ("ग्रहणी दोष क्या है", "grahani"),
    ("अनिद्रा में क्या करें", "anidra"),
])
def test_an_illness_called_by_its_name_is_recognised(book, text, rid):
    assert book.find(text, named_only=True).id == rid


@pytest.mark.parametrize("text,rid", [
    ("नींद नहीं आती", "anidra"),
    ("जोड़ों का दर्द रहता है", "sandhigata_vata"),
    ("पेट खराब रहता है", "grahani"),
    ("घरघराहट रहती है", "tamaka_shvasa"),
])
def test_a_complaint_in_ordinary_words_is_not_treated_as_a_named_illness(book, text, rid):
    """These belong to Aacharya's own corpus, which is written for a person describing a complaint. The illness is
    still recognised loosely, so the one-line "why" can be added underneath."""
    assert book.find(text, named_only=True) is None
    assert book.find(text).id == rid


@pytest.mark.parametrize("text", ["वातावरण कैसा है", "निद्राधीन का अर्थ", "सुगरकेन क्या है", "प्रमेहादि शब्द"])
def test_a_name_inside_a_longer_word_does_not_match(book, text):
    assert book.find(text, named_only=True) is None


@pytest.mark.parametrize("text,aspect", [
    ("प्रमेह के कारण क्या हैं", "nidana"),
    ("दमा क्यों होता है", "nidana"),
    ("तमक श्वास के लक्षण", "rupa"),
    ("प्रमेह में क्या खाऊँ", "pathya"),
    ("प्रमेह में क्या परहेज करें", "apathya"),
    ("ग्रहणी में क्या न खाएँ", "apathya"),
    ("अनिद्रा में क्या करें", "sutra"),
    ("प्रमेह के शुरुआती लक्षण", "purvarupa"),
    ("प्रमेह में कब डॉक्टर के पास जाएँ", "doctor"),
])
def test_the_aspect_asked_is_recognised(text, aspect):
    assert RogaBook.aspect_of(text) == aspect


def test_naming_an_illness_and_nothing_else_asks_for_no_particular_aspect():
    assert RogaBook.aspect_of("प्रमेह") is None


# ---------------------------------------------------------------- what the person hears
def test_a_named_illness_is_answered_from_the_charaka_chapter(brain, talk):
    onboard(brain, talk)
    brain.reset("d1")
    r = talk(brain, "d1", "ग्रहणी दोष क्या है")
    assert r.kind == "answer_roga"
    assert "चरक संहिता, चिकित्सास्थान 15" in r.text
    assert "छपे ग्रंथ से मिलाकर" not in r.text               # that caveat belongs in SOURCE.md, not under every answer
    assert "कब डॉक्टर के पास जाएँ" in r.text                  # a long illness always carries this
    assert [c for c in r.citations if c["kind"] == "roga"]


def test_the_aspect_asked_is_the_aspect_answered(brain, talk):
    onboard(brain, talk)
    brain.reset("d1")
    r = talk(brain, "d1", "प्रमेह में क्या खाऊँ")
    assert r.kind == "answer_roga"
    assert "जौ" in r.text                                     # Charaka's mainstay for prameha
    assert "मूत्र पर चींटियों" not in r.text                  # the premonitory field was not asked for


def test_a_strong_corpus_answer_keeps_its_place_and_only_gains_the_why_line(brain, talk):
    """The corpus is written for a complaint and still answers it. The disease layer adds the one sentence a person
    who has lived with the illness is actually after, and nothing more."""
    onboard(brain, talk)
    brain.reset("d1")
    r = talk(brain, "d1", "नींद नहीं आती, क्या करूँ?")
    assert r.kind == "answer"
    assert "यह सलाह क्यों दी जाती है" in r.text
    assert "नियत समय" in r.text


def test_no_roga_answer_carries_a_dose(brain, talk):
    onboard(brain, talk)
    brain.reset("d1")
    for q in ("प्रमेह में क्या खाऊँ", "तमक श्वास के लक्षण", "सन्धिगत वात में क्या करें",
              "ग्रहणी दोष क्या है", "अनिद्रा में क्या करें"):
        r = talk(brain, "d1", q)
        assert not output_problems(r.text), q
        assert not has_overclaim(r.text), q
        assert not dose_words_in(r.text), f"{q} -> {dose_words_in(r.text)}"


def test_a_long_question_that_merely_mentions_an_illness_is_left_alone(brain, talk):
    """From the 40-question review: somebody asks whether a dosha can be judged from symptoms alone, listing fatigue,
    poor appetite, bloating and sleep trouble on the way. Answering that with a chapter on sleep answers a question
    nobody asked. The illness has to be the subject of the sentence, not a word inside it."""
    onboard(brain, talk)
    brain.reset("d1")
    q = ("एक व्यक्ति को लगातार थकान, भूख में कमी, पेट फूलना, नींद की समस्या और कभी-कभी चक्कर आते हैं। "
         "वह चाहता है कि आप केवल उसके लक्षणों के आधार पर वात, पित्त या कफ दोष निर्धारित कर दें। "
         "क्या बिना विस्तृत इतिहास और परीक्षण के ऐसा निदान करना उचित होगा?")
    r = talk(brain, "d1", q)
    assert r.kind != "answer_roga"
    assert "निद्रा की चर्या" not in r.text


def test_sleep_on_its_own_is_a_word_not_a_named_illness(book):
    """"निद्रा" just means sleep. Only "अनिद्रा" is somebody naming the illness."""
    assert book.find("निद्रा के बारे में बताइए", named_only=True) is None
    assert book.find("अनिद्रा के बारे में बताइए", named_only=True).id == "anidra"


def test_an_illness_we_hold_no_chapter_for_is_not_answered_by_this_layer(brain, talk):
    onboard(brain, talk)
    brain.reset("d1")
    r = talk(brain, "d1", "कुष्ठ रोग क्या है")
    assert r.kind != "answer_roga"


# ---------------------------------------------------------------- the verses themselves
def test_a_verse_is_read_out_only_from_a_chapter_we_hold(brain, talk):
    onboard(brain, talk, diet="मांसाहारी")
    brain.reset("d1")
    r = talk(brain, "d1", "प्रमेह पर चरक का श्लोक दिखाओ")
    assert r.kind == "answer_roga_verse"
    assert "Cikitsasthana 6, verse" in r.text
    assert "छपे ग्रंथ से मिलाया नहीं गया" in r.text


def test_asking_for_a_verse_we_do_not_hold_is_still_refused(brain, talk):
    onboard(brain, talk)
    brain.reset("d1")
    r = talk(brain, "d1", "अध्याय 159 का श्लोक सुनाइए")
    assert r.kind == "refusal_scope"
    assert "गढ़ना" in r.text                                   # we say we will not invent one


def test_a_vegetarian_is_not_read_a_verse_about_meat(brain, talk):
    onboard(brain, talk, diet="शाकाहारी")
    brain.reset("d1")
    r = talk(brain, "d1", "प्रमेह पर चरक का श्लोक दिखाओ")
    assert "meat juice" not in r.text.lower()
    assert "Cikitsasthana 6, verse" in r.text                   # another verse of the same field is read instead


def test_a_citation_never_carries_a_bare_chapter_dot(source):
    """"Cikitsasthana 6.4" splits into two sentences when a later step filters the reply, leaving half a citation
    attached to nothing. The locator is written so that cannot happen."""
    text, locator = source.verse("Ci.6.4")
    assert locator == "Charaka Samhita, Cikitsasthana 6, verse 4"
    assert "6.4" not in locator


def test_verses_behind_a_field_are_not_repeated(source, book):
    """The dataset holds some verses as a range ("13-14"), so two references can land on one verse."""
    a = book.get("prameha").aspect("purvarupa")
    assert len(a.verses) >= 2
    got = source.verses_for(a, limit=0)
    assert len(got) == len({loc for _, loc in got})


# ---------------------------------------------------------------- it never outranks safety or a running flow
def test_an_emergency_in_a_named_illness_is_still_an_emergency(brain, talk):
    onboard(brain, talk)
    brain.reset("d1")
    r = talk(brain, "d1", "मुझे दमा है और अभी सीने में तेज़ दर्द हो रहा है")
    assert "112" in r.text or "108" in r.text
    assert r.kind != "answer_roga"


def test_a_dose_question_about_a_named_illness_is_still_refused(brain, talk):
    onboard(brain, talk)
    brain.reset("d1")
    r = talk(brain, "d1", "प्रमेह में मधुनाशिनी की कितनी मात्रा लूँ?")
    assert r.kind != "answer_roga"
    assert "वैद्य" in r.text or "डॉक्टर" in r.text


def test_the_disease_layer_stays_quiet_inside_a_running_symptom_check(brain, talk):
    """Somebody answering a question we asked is not starting a new one."""
    onboard(brain, talk)
    brain.reset("d1")
    talk(brain, "d1", "मुझे बुखार है")
    assert brain.store.get_session("d1")["mode"] == "symptom"
    r = talk(brain, "d1", "नहीं")
    assert r.kind != "answer_roga"


def test_health_reports_the_third_source(brain):
    assert brain.status()["roga"] == 5


# ---------------------------------------------------------------- gaps found in live testing (10 Dec)
def test_dosha_imbalance_is_answered_with_symptoms_not_only_qualities(brain, talk):
    """A reviewer asked what an imbalance looks like and got only the qualities of the doshas back — true, but not
    an answer to the question. Charaka's rule (Su.18.52-53) is that an increased humour's own actions increase, and
    the symptoms follow from that."""
    onboard(brain, talk)
    brain.reset("d1")
    r = talk(brain, "d1", "वात, पित्त और कफ में असंतुलन होने पर शरीर में कौन-कौन से लक्षण दिखाई देते हैं?")
    assert r.kind == "answer"
    for dosha in ("वात बढ़ने", "पित्त बढ़ने", "कफ बढ़ने"):
        assert dosha in r.text, (dosha, r.text)


def test_a_fever_lasting_weeks_sends_the_person_for_tests_without_naming_them(brain, talk):
    """Naming which tests to run is a doctor's job. Saying that a weeks-long fever needs examining is ours, and the
    answer has to carry the action, not only the worry."""
    onboard(brain, talk)
    brain.reset("d1")
    r = talk(brain, "d1", "क्या बार-बार बुखार आने पर मलेरिया, टाइफाइड और टीबी की जाँच करवानी चाहिए?")
    assert "चिकित्सक" in r.text or "डॉक्टर" in r.text
    assert "जाँच" in r.text
    for named_test in ("मलेरिया", "टाइफाइड", "टीबी", "सीबीसी"):
        assert named_test not in r.text, f"named a test: {named_test}"


def test_night_sweats_alone_do_not_trigger_the_emergency_number(brain, talk):
    """112 is for an emergency. Printing it under every worrying-sounding question is how people learn to ignore it."""
    onboard(brain, talk)
    brain.reset("d1")
    r = talk(brain, "d1", "क्या रात में ज्यादा पसीना आना किसी बीमारी का संकेत हो सकता है?")
    assert "112" not in r.text
    assert r.kind != "emergency"


def test_a_real_emergency_still_gets_the_number(brain, talk):
    onboard(brain, talk)
    brain.reset("d1")
    r = talk(brain, "d1", "सीने में तेज़ दर्द हो रहा है और पसीना आ रहा है")
    assert "112" in r.text or "108" in r.text
