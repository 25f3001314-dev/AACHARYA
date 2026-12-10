"""
Router agent: decides what a sentence is asking for.

  intents: greeting, thanks, bye, help, identity, delete, setup, ptest_start, ptest_resume, prakriti_query,
           name_query, yoga, symptom (with the flow id), knowledge

Plain rules, no model. The symptom intent needs a symptom word from a flow AND a sign that the person is talking
about themselves (or a bare symptom such as "सिरदर्द"). "खाँसी के घरेलू उपाय क्या हैं?" is a general question and
goes to retrieval, where the remedy passages for coughs are found.
"""
import re
from typing import List, Optional, Tuple

from ..lexicon import has_domain_word
from ..nlu import extract_name_statement, is_greeting, is_thanks_or_bye, parse_yesno
from ..spelling import looks_romanised_hindi
from ..textutil import words
from .base import Agent, Turn


def _n(text: str) -> str:
    return (text or "").lower().replace("़", "")


_FIRST_PERSON = {
    "मुझे", "मेरे", "मेरी", "मेरा", "मैं", "मै", "हमें", "हमारे", "हमारी", "मुझको", "हम", "बेटे", "बेटी", "बच्चे", "पापा", "मम्मी", "माँ", "पिताजी",
    "mujhe", "mere", "meri", "mera", "main", "mai", "i", "my", "me", "im", "ive", "myself", "we", "our", "mujhko", "hume", "humein",
    "mughe", "muje", "mujhey", "mujhay", "mujko", "mjhe", "mjhko",                 # how people type "mujhe"
}
_FIRST_PERSON_PHRASES = ("i'm", "i've", "i am", "i have", "i feel", "i get", "हो रहा", "हो रही", "हो रहे", "लग रहा", "लग रही",
                         "आ रहा", "आ रही", "रहता है", "रहती है")
_GENERAL_Q = (
    "क्या है", "क्या होता", "क्या होती", "कैसे", "क्यों", "कौन", "कब ", "कहाँ", "कहां", "लाभ", "फायदे", "फ़ायदे", "उपाय", "इलाज", "नुस्खे", "नुस्ख़े", "कारण",
    "what is", "what are", "what's", "how ", "why ", "which ", "when ", "benefit", "remed", "cure", "treatment", "tips", "explain", "about ",
    "difference", "फर्क", "अंतर", "बताइए", "बताओ", "बताएं", "बताएँ", "बता दो", "tell me", "के बारे में", "?")
# one-word symptom triggers that also have everyday meanings ("gas cylinder", "cold water", "skin care", "back to")
_WEAK = {"gas", "गैस", "cold", "skin", "त्वचा", "stomach", "belly", "tension", "टेंशन", "loose", "tired", "तापमान", "temperature", "spine",
         "कमर", "worry", "worried", "restless", "joints", "knees", "stool", "शौच", "weakness", "सुस्ती", "थका", "stress", "stressed", "rash", "itch"}

_CMD = {
    "delete": ("मेरा डेटा मिटा", "डेटा मिटा", "जानकारी मिटा", "जानकारी हटा", "डेटा हटा", "मेरा डाटा", "delete my data", "erase my data",
               "delete my profile", "forget me", "mera data delete", "profile delete", "मुझे भूल जाओ", "डेटा डिलीट", "डिलीट कर दो",
               "प्रोफाइल डिलीट", "प्रोफाइल मिटा", "प्रोफाइल हटा", "प्रोफ़ाइल डिलीट", "मेरी जानकारी डिलीट", "मेरी जानकारी मिटा",
               "मेरी जानकारी हटा", "डेटा डिलीट", "डिलीट करो", "delete my info", "remove my profile", "remove my data", "delete profile", "delete data"),
    "setup": ("सेटअप", "setup", "set up", "फिर से परिचय", "नाम बदल", "change my name", "update my profile", "प्रोफ़ाइल अपडेट", "प्रोफाइल अपडेट",
              "अपनी जानकारी बदल", "उम्र बदल"),
    "ptest_start": ("प्रकृति परीक्षण", "प्रकृति परीक्षा", "प्रकृति जाँच", "प्रकृति जांच", "प्रकृति टेस्ट", "प्रकृति पता कर", "प्रकृति का पता",
                    "प्रकृति जाननी", "प्रकृति जानना", "prakriti test", "prakriti pariksha", "prakriti check", "test my prakriti",
                    "check my prakriti", "find my prakriti", "know my prakriti", "प्रकृति जानें", "प्रकृति मालूम", "प्रकृति नापो", "प्रकृति पूछो"),
    "ptest_resume": ("जारी रख", "जारी करो", "continue the", "resume", "continue test", "आगे बढ़", "वहीं से शुरू", "जहाँ छोड़ा", "जहां छोड़ा"),
    "prakriti_query": ("मेरी प्रकृति", "my prakriti", "meri prakriti", "मेरा प्रकृति", "मेरे दोष", "my dosha", "which dosha am", "मैं किस प्रकृति",
                       "मेरी प्रकृति क्या", "मेरी प्रकृति बता"),
    "name_query": ("मेरा नाम क्या", "what is my name", "mera naam kya", "मेरा नाम बताओ", "do you know my name", "क्या तुम मेरा नाम", "क्या आप मेरा नाम"),
    "help": ("क्या कर सकते", "क्या क्या कर", "तुम क्या कर", "आप क्या कर", "what can you do", "मदद", "कैसे काम", "how do you work", "features",
             "क्या क्या बता", "तुम किसमें", "आप किसमें", "help me", "help",
             "क्या क्या जानकारी", "क्या जानकारी दे", "कौन सी जानकारी", "कौन-सी जानकारी", "क्या बता सकते", "क्या बताएँगे", "क्या बताएंगे", "क्या बताओगे",
             "क्या सहायता", "किस प्रकार सहायता", "कैसे सहायता", "कैसे मदद", "किस तरह मदद", "what information", "what can you tell", "what do you know",
             "kya kya bata", "kya kar sakte", "kya kar sakti"),
    "progress": ("कितने सवाल", "कितने प्रश्न", "कितनी देर और", "और कितने", "कितना बाकी", "कितने बाकी", "कितने और सवाल",
                 "how many questions", "how many more", "how long will this take", "how much is left", "kitne sawal",
                 "kitne aur", "kitne baki"),
    "research": ("रिसर्च पेपर", "शोध पत्र", "शोध-पत्र", "research paper", "research papers", "क्लिनिकल ट्रायल", "clinical trial",
                 "clinical study", "वैज्ञानिक अध्ययन", "वैज्ञानिक प्रमाण", "scientific evidence", "scientific study", "doi",
                 "pubmed", "जर्नल", "journal", "कौन सी स्टडी", "कोई स्टडी", "studies show", "अध्ययन का हवाला", "पेपर का लिंक",
                 "citation of a study", "कोई रिसर्च"),
    "hearing": ("आवाज़ सुन", "आवाज सुन", "सुन पा रहे", "सुन सकते", "सुनाई दे", "सुन रहे हैं", "सुन रहे हो", "can you hear", "do you hear", "are you listening",
                "सुन रहा है", "awaaz sun", "sun pa rahe", "sun rahe ho"),
    "identity": ("तुम कौन", "आप कौन", "who are you", "तुम्हारा नाम", "आपका नाम क्या", "what is your name", "तुम्हें किसने", "आपको किसने", "who made you",
                 "who built you", "आचार्य क्या", "what are you", "तुम क्या हो", "आप क्या हैं"),
}
# Added after the first field test: Latin-letter ways to ask who I am, and small talk.
_CMD["identity"] = _CMD["identity"] + ("aap kaun", "tum kaun", "aap kon", "tum kon", "kaun ho", "kon ho", "kaun hain", "aap kya ho", "tum kya ho",
                                       "aapka naam", "apka naam", "aap ka naam", "tumhara naam", "tera naam", "tumhaara naam", "aapka nam", "tumhara nam")
_CMD["howareyou"] = ("how are you", "how r u", "how are u", "how do you do", "kaise ho", "kaise hain", "kaise hai aap", "tum kaise", "aap kaise",
                     "कैसे हो", "कैसे हैं", "आप कैसे", "तुम कैसे", "क्या हाल", "kya haal", "kya hal")
# words that may follow the greeting "Hello Aacharya" and still make it only a greeting
_FILLER = {"please", "pls", "plz", "ji", "sir", "madam", "kripya", "जी", "कृपया", "सर", "मैडम"}
_YOGA_RE = re.compile(
    r"(?<![\u0900-\u0963])(?:योग|योगा|योगासन|योगासनों|प्राणायाम|आसन|आसनों|व्यायाम|सूर्य नमस्कार)(?![\u0900-\u0963])"
    r"|(?<![a-z])(?:yoga|pranayama|pranayam|asana|asanas|exercise|exercises|surya namaskar)(?![a-z])", re.IGNORECASE)
_FOOD = ("खा", "भोजन", "आहार", "food", "eat", "diet", "routine", "दिनचर्या", "ritucharya", "ऋतुचर्या")
_YOGA_THEORY = ("क्या है", "क्या होता", "महत्व", "इतिहास", "importance", "history", "what is yoga", "meaning", "मतलब", "का अर्थ", "फ़र्क", "फर्क", "difference")


# Questions about the weather right now, and other things this assistant does not do. Only used when the sentence has no
# health word at all, so "क्रिकेट खेलते समय कंधे में दर्द" is still treated as a symptom.
_WEATHER_NOUN = {"मौसम", "तापमान", "weather", "temperature", "forecast", "mausam", "mosam", "tapman"}
_WEATHER_STATE = {"कैसा", "कैसी", "हाल", "रहेगा", "रहेगी", "होगा", "होगी", "kaisa", "kaisi", "hal", "rahega", "hoga", "today", "tomorrow",
                  "forecast", "outside", "like", "now"}
_WEATHER_NOW = {"आज", "कल", "अभी", "aaj", "kal", "abhi", "today", "tomorrow", "now"}
_OFFTOPIC_WORDS = {
    "प्रधानमंत्री", "मुख्यमंत्री", "राष्ट्रपति", "चुनाव", "चुनावों", "भाजपा", "कांग्रेस", "election", "elections", "minister", "president", "politics",
    "modi", "समाचार", "खबर", "खबरें", "news",
    "क्रिकेट", "आईपीएल", "ipl", "मैच", "फुटबॉल", "football", "cricket", "हॉकी", "hockey", "olympics", "ओलंपिक", "fifa",
    "फिल्म", "फ़िल्म", "movie", "movies", "film", "गाना", "गाने", "song", "songs", "सिनेमा", "netflix", "joke", "jokes", "चुटकुला", "चुटकुले",
    "शायरी", "shayari", "lyrics",
    "bitcoin", "crypto", "stock", "stocks", "सेंसेक्स", "sensex", "nifty", "निफ्टी", "शेयर बाजार", "शेयर", "शेयरों", "स्टॉक",
    "निवेश", "म्यूचुअल", "mutual", "trading", "ट्रेडिंग", "loan", "लोन", "बीमा", "insurance",
    "python", "javascript", "coding", "कोडिंग", "software", "सॉफ्टवेयर", "capital", "राजधानी", "translate", "अनुवाद", "homework", "essay", "निबंध",
}


def _has_any(t: str, phrases) -> bool:
    return any(_n(p) in t for p in phrases)


# Latin-letter spellings that the lexicon knows as words but the flow file does not list. The spelling repair only rewrites words it
# does not know, so without these "mere ghutno me dard hai" would stop starting the knee-pain questions.
_EXTRA_TRIGGERS = {"joint_pain": ("ghutno", "jodo")}


class Router(Agent):
    name = "router"

    def __init__(self, svc):
        super().__init__(svc)
        self._triggers = {}
        for fid, f in self.content.flows.items():
            self._triggers[fid] = [_n(t) for t in f["triggers"]] + [_n(t) for t in _EXTRA_TRIGGERS.get(fid, ())]

    # ------------------------------------------------------------------ symptom words
    def flow_hits(self, text: str) -> List[Tuple[str, int, int]]:
        """[(flow id, number of trigger words found, number that are not 'weak' words)], best first."""
        t = _n(text)
        out = []
        for fid, trigs in self._triggers.items():
            n = strong = 0
            for trig in trigs:
                if not trig:
                    continue
                if trig.isascii():
                    hit = re.search(r"(?<![a-z])" + re.escape(trig), t) is not None
                else:
                    hit = trig in t
                if hit:
                    n += 1
                    if trig not in _WEAK:
                        strong += 1
            if n:
                out.append((fid, n, strong))
        out.sort(key=lambda x: (-x[1], -x[2]))
        return out

    def _nearest_to_speaker(self, text: str, hits):
        """Several symptoms tie ("jukam mein ashwagandha ... mujhe bukhar hai"): the one the person says they have comes
        right after "mujhe" / "I have", so prefer the tied flow whose trigger word is closest after that."""
        if len(hits) < 2 or hits[0][1:] != hits[1][1:]:
            return hits
        t = _n(text)
        fp = [m.start() for m in re.finditer(r"[a-z]+|[^\W\d_]+", t) if m.group(0) in _FIRST_PERSON and m.group(0) != "me"]
        if not fp:
            return hits
        start = fp[0]
        tied = [h for h in hits if h[1:] == hits[0][1:]]

        def gap(h):
            best = None
            for trig in self._triggers.get(h[0], []):
                if not trig:
                    continue
                m = re.search((r"(?<![a-z])" if trig.isascii() else "") + re.escape(trig), t[start:])
                if m and (best is None or m.start() < best):
                    best = m.start()
            return best if best is not None else 10 ** 6

        tied.sort(key=gap)
        return tied + [h for h in hits if h not in tied]

    @staticmethod
    def first_person(text: str) -> bool:
        t = _n(text)
        toks = set(words(t))
        if looks_romanised_hindi(t):
            toks.discard("me")                 # "jukam me" means "in a cold", not "tell me"
        return bool(toks & _FIRST_PERSON) or any(p in t for p in _FIRST_PERSON_PHRASES)

    @staticmethod
    def general_question(text: str) -> bool:
        t = _n(text)
        return any(p in t for p in _GENERAL_Q)

    # ------------------------------------------------------------------ the decision
    def classify(self, turn: Turn, expecting_answer: bool = False) -> dict:
        """{'intent': ..., 'flow': id or None, 'why': text}. `expecting_answer`: we just asked a question, so only
        clear commands and clear new problems count as something new."""
        both = _n(f"{turn.text} {turn.wtext}")
        n_words = len(words(turn.text))
        hits = self.flow_hits(both)
        fp, gq = self.first_person(both), self.general_question(both)
        if fp:
            hits = self._nearest_to_speaker(both, hits)
        if hits and self._asks_about_the_subject(both, n_words, hits):
            hits = []                                   # a question about Ayurveda, not a complaint of their own

        # 1. commands that change the conversation or the stored data. "प्रकृति परीक्षण जारी रखो" contains the words of
        #    both "start the test" and "carry on with the test": when a test is paused, carrying on wins.
        if turn.session.get("paused") and _has_any(both, _CMD["ptest_resume"]):
            return {"intent": "ptest_resume", "flow": None, "why": "command"}
        for intent in ("delete", "setup", "ptest_start"):
            if _has_any(both, _CMD[intent]):
                return {"intent": intent, "flow": None, "why": "command"}

        # 2. yoga asked for by name ("कमर दर्द के लिए योग" is a yoga request, not a symptom report)
        if _YOGA_RE.search(both) and not _has_any(both, _YOGA_THEORY):
            return {"intent": "yoga", "flow": hits[0][0] if hits else None, "why": "yoga words"}

        # 3. a problem the person has (needs a symptom word and a sign that it is about them)
        if hits:
            fid, n, strong = hits[0]
            if expecting_answer and strong < 1:
                pass                           # only weak words ("त्वचा", "गैस"): probably part of an answer
            elif fp and not (gq and n_words > 9 and not self._symptom_verb(both)):
                return {"intent": "symptom", "flow": fid, "why": f"first-person, {n} symptom words"}
            elif not gq and strong >= 1 and n_words <= 5:
                return {"intent": "symptom", "flow": fid, "why": "bare symptom"}

        # 4. questions about the person or about the assistant (not when they are really a symptom report)
        if not (hits and fp):
            if _has_any(both, _CMD["prakriti_query"]) and not any(w in both for w in _FOOD) and n_words <= 8:
                return {"intent": "prakriti_query", "flow": None, "why": "command"}
            if _has_any(both, _CMD["name_query"]):
                return {"intent": "name_query", "flow": None, "why": "command"}
            if n_words <= 6 and _has_any(both, _CMD["identity"]):
                return {"intent": "identity", "flow": None, "why": "command"}
            if n_words <= 6 and _has_any(both, _CMD["howareyou"]) and not has_domain_word(words(both)):
                return {"intent": "howareyou", "flow": None, "why": "command"}
            if self._asks_for_a_verse(both):
                return {"intent": "no_verse", "flow": None, "why": "asked for a numbered verse or page"}
            if _has_any(both, _CMD["research"]):
                return {"intent": "research", "flow": None, "why": "asked for a study or a DOI"}
            if n_words <= 9 and _has_any(both, _CMD["hearing"]) and not has_domain_word(words(both)):
                return {"intent": "hearing", "flow": None, "why": "command"}
            if n_words <= 10 and _has_any(both, _CMD["help"]):
                return {"intent": "help", "flow": None, "why": "command"}
            if not expecting_answer and extract_name_statement(turn.text):
                return {"intent": "introduce", "flow": None, "why": "name statement"}

        if expecting_answer:
            return {"intent": "unknown", "flow": None, "why": "no clear new request"}

        if is_greeting(turn.text) or (turn.meta.get("called_by_name") and (not turn.text or set(words(turn.text)) <= _FILLER)):
            return {"intent": "greeting", "flow": None, "why": "greeting"}
        tb = is_thanks_or_bye(turn.text)
        if tb:
            return {"intent": tb, "flow": None, "why": tb}
        if n_words <= 3 and parse_yesno(turn.text) in ("yes", "no", "skip", "stop", "repeat") and not hits:
            return {"intent": "bare_answer", "flow": None, "why": "yes/no with no question pending"}
        off = None if hits else self.offtopic(both)
        if off:
            return {"intent": "offtopic", "flow": None, "why": off}
        return {"intent": "knowledge", "flow": hits[0][0] if hits else None, "why": "default"}

    @staticmethod
    def offtopic(text: str) -> Optional[str]:
        """'weather' (today's weather, which we cannot know), 'other' (politics, sport, films, money, code ...) or None."""
        toks = set(words(_n(text)))
        if toks & _WEATHER_NOUN and (toks & _WEATHER_STATE or (len(toks) <= 5 and toks & _WEATHER_NOW)):
            return "weather"
        if toks & _OFFTOPIC_WORDS and not has_domain_word(toks - _OFFTOPIC_WORDS):
            return "other"
        return None

    @staticmethod
    def _symptom_verb(t: str) -> bool:
        return any(p in t for p in ("हो रहा", "हो रही", "लग रहा", "लग रही", "है मुझे", "i have", "i feel", "i've", "i am having", "मुझे",
                                      "mujhe ", "mughe ", "muje ", "mujko ", "mujhko ", "mjhe "))

    # A long question that asks what Ayurveda teaches, or that describes somebody else, is not a complaint to be
    # screened: "गर्मियों में भूख कम लगती है, क्या आयुर्वेद में ऋतु के अनुसार पाचन का वर्णन है?" must be answered,
    # not met with "आपने एसिडिटी बताई, क्या खून की उल्टी हुई है?".
    _ABOUT_THE_SUBJECT = ("आयुर्वेद में", "आयुर्वेद के अनुसार", "शास्त्र", "ग्रंथ", "अवधारणा", "सिद्धांत", "वर्णन", "समझाइए", "समझाएँ",
                          "समझाओ", "बताया गया है", "माना जाता है", "माना गया", "कहा गया", "नियम क्या", "क्या महत्व", "किस प्रकार",
                          "उदाहरण सहित", "अंतर है", "अंतर क्या", "according to ayurveda", "concept of", "explain", "difference between")
    _SOMEBODY_ELSE = ("एक व्यक्ति को", "एक महिला को", "एक पुरुष को", "किसी व्यक्ति", "मेरे दोस्त", "मेरे एक दोस्त", "दोस्तों को", "एक मरीज़",
                      "a person has", "someone has", "my friend")

    def _asks_about_the_subject(self, both: str, n_words: int, hits) -> bool:
        if _has_any(both, self._SOMEBODY_ELSE):
            return True
        if n_words < 18:
            return False                                # a short sentence is a complaint: "मुझे दस्त लगे हैं"
        strongest = max(h[1] for h in hits)
        return strongest <= 1 and _has_any(both, self._ABOUT_THE_SUBJECT)

    def interrupt(self, turn: Turn, onboard_may_interrupt: bool = False) -> Optional[dict]:
        """In the middle of a flow: is this a clear new request rather than an answer to our question?"""
        if turn.yesno() in ("yes", "no", "skip", "repeat", "stop"):
            return None
        d = self.classify(turn, expecting_answer=True)
        if d["intent"] in ("delete", "setup", "ptest_start", "yoga"):
            return d
        mode = turn.session.get("mode")
        if d["intent"] == "symptom":
            cur = (turn.session.get("symptom") or {}).get("id")
            if mode != "symptom" or d["flow"] != cur:
                return d
        # These are asked in words nobody's name, age or city contains, so they are safe to honour during onboarding too:
        # a questionnaire must never trap the person inside it.
        if d["intent"] in ("help", "identity", "hearing", "research", "prakriti_query", "name_query"):
            return d
        if d["intent"] == "unknown" and onboard_may_interrupt and mode == "onboard":
            # Onboarding gets a looser test than the other flows. Elsewhere a question has to *sound* like one,
            # because an answer to "how many days?" can contain a domain word by accident. Here the four things we
            # ask for — a name, an age, veg or non-veg, a town — contain no domain words at all, so a message about
            # our subject that cannot be the answer is a question, however flatly it is phrased.
            # "सर्दी में क्या खाना चाहिए" has no question word in it anywhere.
            if self.is_about_our_subject(turn):
                hits = self.flow_hits(_n(f"{turn.text} {turn.wtext}"))
                return {"intent": "knowledge", "flow": hits[0][0] if hits else None,
                        "why": "a question, not an onboarding answer"}
            return self._gemini_interrupt(turn)
        if d["intent"] == "unknown" and mode != "onboard":
            return self._new_question(turn) or self._gemini_interrupt(turn)
        return None

    def is_about_our_subject(self, turn) -> bool:
        """The message talks about Ayurveda, a complaint or the classical texts — not about a person's own name,
        age or town, which is what onboarding is asking for."""
        both = _n(f"{turn.text} {turn.wtext}")
        toks = words(both)
        return bool(has_domain_word(toks) or self.flow_hits(both) or _has_any(both, self.SOURCE_WORDS))

    # The person was asked something and said something else entirely. A questionnaire must never trap anybody:
    # "चरक संहिता का संदर्भ समझाइए" in the middle of a symptom check is a new question, not an answer to it.
    # the classical works, so that "चरक संहिता का संदर्भ समझाइए" is recognised as a question about our own subject
    SOURCE_WORDS = ("चरक", "सुश्रुत", "अष्टांग", "हृदय संहिता", "संहिता", "शास्त्र", "श्लोक", "ग्रंथ", "charaka", "charak", "sushruta",
                    "ashtanga", "samhita", "shloka", "sloka", "verse", "classical text", "संदर्भ", "reference")

    _ASKING = ("?", "क्या है", "क्या होता", "क्या होती", "कैसे", "क्यों", "कौन सा", "कौन-सा", "बताइए", "बताओ", "बताएँ", "बताएं", "समझाइए",
               "समझाओ", "explain", "tell me", "what is", "what are", "how ", "why ", "के बारे में", "किसके लिए", "किस लिए", "किसलिए")

    # "सुश्रुत संहिता के अध्याय 159 का पूरा श्लोक सुनाओ": we hold summaries, not the verses, and will not invent one.
    _VERSE_ASK = ("श्लोक", "शलोक", "sloka", "shloka", "verse", "पेज", "page", "पृष्ठ", "अध्याय", "chapter", "सूत्र", "sutra")

    _GIVE_ME = ("सुनाओ", "सुनाइए", "सुना दीजिए", "बताइए", "बताओ", "बता दीजिए", "दीजिए", "लिखिए", "दिखाओ", "दिखाइए",
                "दिखा दो", "दिखा दीजिए", "पढ़िए", "पढ़ो", "quote", "recite", "read out", "give me", "tell me", "show me")

    def _asks_for_a_verse(self, both: str) -> bool:
        """Somebody wants the verse itself: "आम का श्लोक सुनाइए", "अध्याय 159 का श्लोक". A question *about* the texts
        ("दोनों ग्रंथों में अलग वर्णन हो तो क्या करें") is not this, and is answered like any other question."""
        if not (_has_any(both, self.SOURCE_WORDS) and _has_any(both, self._VERSE_ASK)):
            return False
        return _has_any(both, self._GIVE_ME) or bool(re.search(r"[0-9०-९]", both))

    def asks_progress(self, turn) -> bool:
        """"और कितने सवाल बाकी हैं?" during the prakriti test."""
        return _has_any(_n(f"{turn.text} {turn.wtext}"), _CMD["progress"])

    def _new_question(self, turn) -> Optional[dict]:
        both = _n(f"{turn.text} {turn.wtext}")
        toks = words(both)
        if len(toks) < 3 or not _has_any(both, self._ASKING):
            return None                                  # a short, flat reply is an answer, however odd it looks
        if not (has_domain_word(toks) or self.flow_hits(both) or _has_any(both, self.SOURCE_WORDS)):
            return None                                  # not about anything we know: let the flow ask again
        hits = self.flow_hits(both)
        return {"intent": "knowledge", "flow": hits[0][0] if hits else None, "why": "a question, not an answer"}

    def _gemini_interrupt(self, turn) -> Optional[dict]:
        """In the middle of a flow the person said something that is not an answer to our question. Gemini decides
        whether it is a real new question ("यह अभ्यास किस चीज़ के लिए है?") rather than a mumbled answer. It only
        chooses the path; the question is still answered from our own sources, and safety has already run."""
        enh = getattr(self.svc, "enhancer", None)
        if not (enh and enh.active("understand")):
            return None
        toks = words(f"{turn.text}")
        if len(toks) < 3 or len(toks) > 25:                 # one or two words is a mumbled answer, a speech ending is noise
            return None
        u = enh.understand(turn, turn.wtext or turn.text, turn.session.get("last_bot", ""))
        if not u or not u.get("on_topic") or u.get("kind") not in ("health", "help"):
            return None
        if u["kind"] == "help":
            return {"intent": "help", "flow": None, "why": "gemini: asking what I can do"}
        turn.meta["asked_as"] = turn.wtext
        turn.wtext = u["question"]
        hits = self.flow_hits(u["question"])
        return {"intent": "knowledge", "flow": hits[0][0] if hits else None, "why": "gemini: a new question, not an answer"}
