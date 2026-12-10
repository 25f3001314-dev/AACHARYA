"""
The second live review (10 Dec): six questions where Aacharya answered something other than what was asked.

Each test here is one of those questions. They are kept as a file of their own because they came from a person
testing the thing by hand, which turns up a different class of fault from any harness: not a wrong fact, but a
confident answer to a question nobody asked.
"""
from brain.nlu import split_questions
from conftest import onboard


def _ask(brain, talk, q, diet="शाकाहारी"):
    onboard(brain, talk, diet=diet)
    brain.reset("d1")
    return talk(brain, "d1", q)


# ---------------------------------------------------------------- query separation
def test_two_questions_in_one_message_both_get_answered(brain, talk):
    """The reviewer asked about milk with fish and about sleeping after a meal in one message, and got one answer
    about neither. A part that ends in a question mark is a question, whatever words it uses."""
    q = "क्या दूध और मछली एक साथ खाना गलत है? खाना खाने के तुरंत बाद सोने से क्या प्रभाव पड़ता है?"
    assert len(split_questions(q)) == 2
    r = _ask(brain, talk, q, diet="मांसाहारी")
    assert "मछली" in r.text                       # the first question
    assert "कफ" in r.text or "भारीपन" in r.text   # the second


def test_one_question_containing_aur_is_not_split(brain, talk):
    """"दूध और मछली" is one question about two foods, not two questions."""
    assert len(split_questions("क्या दूध और मछली एक साथ खाना गलत है?")) == 1
    assert len(split_questions("मुझे बुखार है और सिर भी दर्द कर रहा है")) == 1
    assert len(split_questions("सर्दियों में क्या खाना चाहिए")) == 1


# ---------------------------------------------------------------- the question actually asked
def test_asking_what_a_vata_person_should_eat_gives_food_not_a_body_type_description(brain, talk):
    r = _ask(brain, talk, "वात प्रकृति वालों को क्या खाना चाहिए?")
    assert "गरम" in r.text and ("घी" in r.text or "भोजन" in r.text)
    assert "दुबले-पतले" not in r.text             # that is the prakriti description, not an answer about food


def test_tea_on_an_empty_stomach_is_answered_about_tea(brain, talk):
    """It used to come back with the rule about dividing the stomach into three parts — fully confident, entirely
    beside the point. A confidently wrong answer is worse than no answer."""
    r = _ask(brain, talk, "खाली पेट चाय पीने से क्या होता है?")
    assert "चाय" in r.text
    assert "तीन हिस्सों" not in r.text


def test_constipation_answer_leads_with_what_to_do(brain, talk):
    r = _ask(brain, talk, "कब्ज के लिए क्या करें?")
    assert "वेग" in r.text or "शौच" in r.text
    assert "चरक" in r.text                        # and it now rests on something classical, not only home practice


def test_acidity_answer_gives_the_cause_when_the_cause_is_asked(brain, talk):
    r = _ask(brain, talk, "एसिडिटी क्यों होती है?")
    assert "पित्त" in r.text
    assert "खट्ट" in r.text or "तीक्ष्ण" in r.text


# ---------------------------------------------------------------- the vegetarian filter
def test_a_vegetarian_who_asks_about_fish_is_answered_about_fish(brain, talk):
    """The filter is there so Aacharya never suggests meat to someone who does not eat it. It is not there to cut
    the subject out of a question the person themselves asked."""
    r = _ask(brain, talk, "क्या दूध और मछली एक साथ खाना गलत है?")
    assert "मछली" in r.text


def test_a_vegetarian_is_still_never_offered_meat_unasked(brain, talk):
    from brain.safety import has_nonveg
    for q in ("प्रोटीन के लिए क्या खाएँ?", "कमज़ोरी में क्या खाना चाहिए?", "ताकत के लिए क्या लें?"):
        r = _ask(brain, talk, q)
        assert not has_nonveg(r.text), (q, r.text)
