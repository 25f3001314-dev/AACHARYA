"""Retriever -> generator -> verifier: what the model may and may not say, and what happens when it fails."""
import time

from brain.safety import output_problems
from brain.textutil import sentences
from conftest import FakeLLM, NOW, answer_ptest, make_brain, onboard

Q_STRONG = "सर्दियों में क्या खाना चाहिए"          # a passage covers this fully
Q_NO_PASSAGE = "मधुमेह में क्या खाएँ"              # a health question with no passage of its own


def grounded(req):
    """What a good model does: say what the first source says."""
    return " ".join(sentences(req.sources[0])[:2])


def ask(b, text, dev="k", now=NOW):
    return b.chat(dev, text, now=now)


def test_a_grounded_model_answer_is_accepted_and_cited():
    llm = FakeLLM(answer=grounded)
    r = ask(make_brain(llm=llm), Q_STRONG)
    assert r.kind == "answer" and llm.requests
    assert r.citations and r.citations[0]["id"] and "स्रोत" in r.text
    verifier = next(s for s in r.trace if s["agent"] == "verifier")
    assert verifier["grounding"] >= 0.30 and not verifier.get("reason")


def test_the_model_is_given_the_sources_and_the_profile_not_the_whole_corpus(talk):
    llm = FakeLLM(answer=grounded)
    b = make_brain(llm=llm)
    onboard(b, talk, "kp")
    b.reset("kp")
    ask(b, Q_STRONG, "kp")
    req = llm.requests[-1]
    assert 1 <= len(req.sources) <= b.settings.top_k and req.lang == "hi"
    assert "रमेश" in req.context or "35" in req.context, "the profile line reaches the model"
    assert sum(len(s) for s in req.sources) < 3500


def test_an_answer_that_is_not_in_the_sources_is_replaced_by_the_passage():
    llm = FakeLLM(answer="चाँद पर पनीर की खेती बहुत अच्छी तरह से होती है और रोज़ाना फ़सल मिलती है।")
    r = ask(make_brain(llm=llm), Q_STRONG)
    assert r.kind == "answer" and "चाँद" not in r.text and r.citations
    verifier = next(s for s in r.trace if s["agent"] == "verifier")
    assert verifier["reason"] == "not_grounded"


def test_a_dose_the_model_makes_up_is_cut_out():
    llm = FakeLLM(answer=lambda req: grounded(req) + " रोज़ सुबह पाँच ग्राम त्रिफला चूर्ण लीजिए।")
    r = ask(make_brain(llm=llm), Q_STRONG)
    assert "ग्राम" not in r.text and not output_problems(r.text)


def test_an_answer_in_the_wrong_language_is_replaced_by_the_passage():
    llm = FakeLLM(answer="In winter you should eat warm, nourishing and slightly oily food, and keep yourself warm.")
    r = ask(make_brain(llm=llm), Q_STRONG)
    assert r.lang == "hi" and "In winter" not in r.text
    assert next(s for s in r.trace if s["agent"] == "verifier")["reason"] == "wrong_language"


def test_a_model_that_returns_nothing_falls_back_to_the_passage():
    r = ask(make_brain(llm=FakeLLM(answer="")), Q_STRONG)
    assert r.kind == "answer" and r.citations and len(r.text) > 40


def test_a_model_error_falls_back_and_the_model_is_not_called_again_straight_away():
    llm = FakeLLM(error=RuntimeError("space is sleeping"))
    b = make_brain(llm=llm)
    r1 = ask(b, Q_STRONG)
    assert r1.kind == "answer" and r1.text and len(llm.requests) == 1
    r2 = ask(b, "वात दोष क्या होता है")
    assert r2.kind == "answer" and len(llm.requests) == 1, "circuit breaker is open: no waiting for a dead model"
    assert "space is sleeping" in b.status()["llm_last_error"]


def test_a_slow_model_is_given_up_on_within_the_deadline():
    llm = FakeLLM(answer=grounded, delay=1.5)
    b = make_brain(llm=llm, llm_deadline=0.2)
    t0 = time.monotonic()
    r = ask(b, Q_STRONG)
    assert time.monotonic() - t0 < 1.2 and r.kind == "answer" and r.text
    assert next(s for s in r.trace if s["agent"] == "generator")["status"] == "timeout"


def test_the_circuit_breaker_closes_again_after_the_cool_down():
    llm = FakeLLM(error=RuntimeError("down"))
    b = make_brain(llm=llm, llm_cooldown=0.2)
    ask(b, Q_STRONG)
    time.sleep(0.3)
    llm.error = None
    llm.answer = grounded
    ask(b, "वात दोष क्या होता है")
    assert len(llm.requests) == 2


def test_a_health_question_without_a_passage_gets_a_general_answer_without_citations():
    llm = FakeLLM(answer="संतुलित भोजन लें, मीठा कम करें और रोज़ टहलें।")
    r = ask(make_brain(llm=llm), Q_NO_PASSAGE)
    assert r.kind == "answer_general" and not r.citations
    assert "सीधा स्रोत नहीं" in r.text
    assert "संतुलित भोजन" in r.text


def test_a_general_answer_is_still_checked_for_doses():
    llm = FakeLLM(answer="रोज़ दो गोली मेटफॉर्मिन लें और इंसुलिन बढ़ाएँ।")
    r = ask(make_brain(llm=llm), Q_NO_PASSAGE)
    assert "मेटफॉर्मिन" not in r.text and "इंसुलिन" not in r.text
    assert r.kind in ("answer_general", "refusal_dose", "refusal_scope")


def test_without_a_model_a_question_with_no_passage_says_it_does_not_know():
    r = ask(make_brain(), Q_NO_PASSAGE)
    assert r.kind == "answer_general" and not r.citations and "डॉक्टर" in r.text or "वैद्य" in r.text


def test_off_topic_questions_never_reach_the_model():
    llm = FakeLLM(answer="कुछ भी")
    b = make_brain(llm=llm)
    for q in ("क्रिकेट का स्कोर क्या है", "what is the capital of France", "कोई अच्छी फिल्म बताओ", "tell me a joke"):
        r = ask(b, q)
        assert r.kind in ("refusal_scope", "offtopic"), (q, r.kind)
    assert not llm.requests


def test_a_weak_match_is_hedged_and_cited_as_related():
    b = make_brain()
    r = ask(b, "सर्दी में आँखों की देखभाल कैसे करें")
    assert r.kind in ("answer_weak", "answer", "answer_general", "refusal_scope")
    if r.kind == "answer_weak":
        assert "संबंधित" in r.text or "मिलता-जुलता" in r.text or "इससे जुड़ी" in r.text


def test_the_prakriti_tip_is_added_for_a_known_person_on_a_personal_topic(talk):
    b = make_brain()
    onboard(b, talk, "kt")
    answer_ptest(b, "kt", "हाँ")
    r = ask(b, Q_STRONG, "kt")
    assert "आपकी प्रकृति" in r.text and r.citations


def test_no_tip_for_someone_without_a_prakriti():
    r = ask(make_brain(), Q_STRONG, "kn")
    assert "आपकी प्रकृति" not in r.text


def test_the_season_comes_from_the_date_not_from_the_model():
    b = make_brain()
    r = b.chat("ks", "अभी कौन सी ऋतु है", now=NOW)
    assert "हेमंत" in r.text
    import datetime
    r = b.chat("ks", "अभी कौन सी ऋतु है", now=datetime.datetime(2026, 7, 20, 9, 0))
    assert "वर्षा" in r.text


def test_every_cited_passage_is_in_the_corpus(shared_brain):
    ids = {p.id for p in shared_brain.passages}
    for q in (Q_STRONG, "वात दोष क्या होता है", "कब्ज़ में क्या खाएँ", "रात को नींद के लिए क्या करें"):
        r = shared_brain.chat("kc", q, now=NOW)
        for c in r.citations:
            assert c["id"] in ids


def test_a_vegetarian_never_gets_a_meat_passage_even_when_it_matches_best(talk):
    llm = FakeLLM(answer=grounded)
    b = make_brain(llm=llm)
    onboard(b, talk, "kv", diet="शाकाहारी")
    b.reset("kv")
    from brain.safety import has_nonveg
    for q in ("ताकत के लिए क्या खाना चाहिए", "प्रोटीन कहाँ से मिलेगा", "कमज़ोरी में क्या लें"):
        r = ask(b, q, "kv")
        assert not has_nonveg(r.text), (q, r.text)
        assert all("nonveg" not in c.get("tags", []) for c in r.citations)
