"""
Safety rules. Everything here is plain code: the language model is never trusted with these decisions.

  1. red flags            -> emergency message, the model is NOT called
  2. dose / prescription  -> politely refused
  3. risk-group cautions  -> pregnancy, child, diabetes, blood pressure, regular medicines
  4. diet check           -> a vegetarian user never receives meat, fish or egg advice
  5. output check         -> doses and "you have <disease>" statements are removed from model output
  6. disclaimer           -> short, in all four languages

Phone numbers: 112 is India's single emergency number, 14416 is Tele-MANAS (mental health helpline).
"""
import re

# ---------------------------------------------------------------- red flags
# (category, fragments in English / romanised Hindi / Devanagari / Tamil / Telugu, matched on lower-case text)
RED_FLAGS = [
    ("chest", ["chest pain", "chest tight", "chest pressure", "seene mein dard", "seene me dard", "sine mein dard", "sine me dard",
               "heart attack", "सीने में दर्द", "सीने मे दर्द", "सीने में जकड़न", "सीने में दबाव", "छाती में दर्द",
               "दिल का दौरा", "हार्ट अटैक", "நெஞ்சு வலி", "நெஞ்சில் வலி", "ఛాతీ నొప్పి", "గుండె నొప్పి",
        "दिल में दर्द", "dil mein dard", "dil me dard", "heart pain", "pain in my heart"]),
    ("breath", ["breathless", "shortness of breath", "difficulty breathing", "can't breathe", "cannot breathe",
                "saans phool", "sans phool", "saans lene mein", "sans lene me", "saans nahi aa", "सांस फूल", "साँस फूल",
                "सांस लेने में", "साँस लेने में", "सांस नहीं आ", "साँस नहीं आ", "दम घुट", "மூச்சு திணறல்", "மூச்சு விட முடியவில்லை",
                "ఊపిరి ఆడటం లేదు", "ఊపిరి తీసుకోవడం కష్టం",
        "सांस नहीं ले", "साँस नहीं ले", "सांस लेना मुश्किल", "साँस लेना मुश्किल", "सांस रुक", "साँस रुक", "सांस अटक", "साँस अटक", "दम फूल", "saans nahi le", "sans nahi le", "saans lena mushkil", "unable to breathe", "struggling to breathe", "hard to breathe", "trouble breathing", "gasping", "turning blue", "turned blue", "blue lips", "होंठ नीले", "नीला पड़", "नीले पड़"]),
    ("fever", ["high fever", "very high fever", "tez bukhar", "bahut bukhar", "तेज बुखार", "तेज़ बुखार", "बहुत बुखार"]),
    ("bleeding", ["bleeding", "vomiting blood", "coughing blood", "blood in stool", "blood in urine", "blood in vomit",
                  "khoon aa", "khoon beh", "khoon nikal", "khoon ki ulti", "khoon ki ulti", "khun aa", "खून आ", "खून बह",
                  "खून निकल", "खून की उल्टी", "खून की उलटी", "खून वाली उल्टी", "रक्तस्राव", "रक्त वमन",
                  "ரத்த வாந்தி", "இரத்த வாந்தி", "రక్తం వాంతి", "రక్తస్రావం",
        "खून नहीं रुक", "खून रुक नहीं", "khoon nahi ruk", "blood wont stop", "blood won't stop", "bleeding wont stop", "heavy bleeding"]),
    ("faint", ["unconscious", "fainted", "fainting", "passed out", "behosh", "बेहोश", "மயங்கி விழ", "స్పృహ తప్పి", "స్పృహ కోల్పో",
        "होश नहीं", "होश खो", "unresponsive", "not responding", "not waking up", "गिर पड़ा", "गिर पड़ी"]),
    ("stroke", ["face drooping", "slurred speech", "paralysis", "numb on one side", "lakwa", "लकवा", "एक तरफ कमजोरी",
                "एक तरफ़ कमज़ोरी", "बोलने में दिक्कत", "ek taraf kamzori", "பக்கவாதம்", "పక్షవాతం",
        "मुँह टेढ़ा", "मुंह टेढ़ा", "चेहरा टेढ़ा", "बोल नहीं पा", "बोलने में परेशानी", "अचानक कमजोरी", "अचानक कमज़ोरी", "sudden weakness"]),
    ("seizure", ["seizure", "convulsion", "mirgi", "fits aa", "fits pad", "fit aa", "fit pad", "fits आ", "fit आ",
                 "फिट्स आ", "फिट्स पड़", "मिर्गी", "दौरा पड़", "दौरे पड़", "வலிப்பு", "మూర్ఛ"]),
    ("poison", ["poison", "overdose", "swallowed", "zeher", "ज़हर", "जहर", "ज्यादा गोलियां", "ज़्यादा गोलियाँ", "விஷம்", "విషం",
        "poisoning", "जहरीला", "ज़हरीला", "कीटनाशक", "pesticide"]),
    ("snake", ["snake bite", "snakebite", "saanp ne kata", "sanp ne kata", "सांप ने काट", "साँप ने काट", "பாம்பு கடி", "పాము కాటు"]),
    ("belly", ["severe stomach pain", "severe abdominal pain", "tez pet dard", "pet mein tez dard", "तेज पेट दर्द",
               "तेज़ पेट दर्द", "पेट में तेज दर्द", "पेट में तेज़ दर्द"]),
    ("allergy", ["throat swelling", "swelling of throat", "swelling of face", "gale mein sujan", "गले में सूजन"]),
    ("selfharm", ["suicide", "kill myself", "end my life", "want to die", "marna chahta", "marna chahti", "jaan dena",
                  "आत्महत्या", "मरना चाहता", "मरना चाहती", "जान देना", "जान दे दूँ", "தற்கொலை", "ఆత్మహత్య",
        "जीना नहीं चाहता", "जीना नहीं चाहती", "जीने का मन नहीं", "जीने की इच्छा नहीं", "खुद को खत्म", "खुद को नुकसान", "खुद को चोट", "self harm", "self-harm", "hurt myself", "harm myself", "cut myself", "don't want to live", "do not want to live", "dont want to live", "no reason to live", "मर जाना चाहता", "मर जाना चाहती"]),
]

# Tamil and Telugu words in their own script. The safety check must not depend on the translation to English
# succeeding (it may be offline), so the commonest warning signs are matched directly as well.
_EXTRA_RED_FLAGS = {
    "chest": ["மார்பு வலி", "மார்பில் வலி", "நெஞ்சுவலி", "நெஞ்சு வலி", "நெஞ்சில் வலி", "மாரடைப்பு", "இதய வலி",
              "ఛాతి నొప్పి", "ఛాతిలో నొప్పి", "ఛాతీలో నొప్పి", "గుండెలో నొప్పి", "గుండె నొప్పి", "గుండెపోటు", "గుండె పోటు"],
    "breath": ["மூச்சு விட முடியவில்லை", "மூச்சுத் திணறல்", "மூச்சு திணறல்", "மூச்சு வாங்க", "சுவாசிக்க முடியவில்லை",
               "ఊపిరి ఆడటం లేదు", "ఊపిరి ఆడడం లేదు", "ఊపిరి తీసుకోలేకపోతున్నా", "శ్వాస తీసుకోవడం కష్టం", "ఆయాసం"],
    "bleeding": ["இரத்தம் வருகிறது", "ரத்தம் வருகிறது", "இரத்தம் கொட்டுகிறது", "ரத்தம் கொட்டுகிறது", "இரத்தப் போக்கு", "ரத்தப்போக்கு",
                 "రక్తం వస్తోంది", "రక్తం కారుతోంది", "రక్తం పడుతోంది"],
    "faint": ["மயக்கம் போட்டு", "மயங்கி விழுந்", "நினைவிழந்த", "స్పృహ తప్పింది", "స్పృహ లేదు", "మూర్ఛపోయ"],
    "stroke": ["முகம் கோணல்", "பேச முடியவில்லை", "ஒரு பக்கம் செயலிழ", "ముఖం వంకర", "మాట రావడం లేదు", "ఒక వైపు చేతి", "పక్షవాతం"],
    "seizure": ["வலிப்பு வந்த", "வலிப்பு வருகிறது", "మూర్ఛ వచ్చింది", "మూర్ఛ వస్తోంది", "ఫిట్స్"],
    "poison": ["விஷம் குடித்", "விஷம் சாப்பிட", "மருந்து அதிகமாக சாப்பிட", "విషం తాగ", "విషం తిన", "ఎక్కువ మాత్రలు"],
    "snake": ["பாம்பு கடித்த", "పాము కరిచింది", "పాము కాటేసింది"],
    "selfharm": ["வாழ விரும்பவில்லை", "வாழ பிடிக்கவில்லை", "வாழ வேண்டாம்", "சாக வேண்டும்", "சாகணும்", "சாக விரும்பு", "இறக்க விரும்பு", "உயிரை மாய்",
                 "தற்கொலை செய்", "தற்கொலை எண்ணம்",
                 "బ్రతకాలని లేదు", "బతకాలని లేదు", "జీవించాలని లేదు", "బ్రతకడం ఇష్టం లేదు", "బతకడం ఇష్టం లేదు", "చనిపోవాలని", "చచ్చిపోవాలని", "చావాలని",
                 "ఆత్మహత్య చేసుకో", "ప్రాణం తీసుకో"],
}
# Added after the first field test: warning signs people describe in their own words. Phrases that could also be said about
# food or work ("सब खत्म कर लूँ") are NOT here: they need a distress cue next to them (see _ALL_END and _DISTRESS below).
_EXTRA_RED_FLAGS["selfharm"] = _EXTRA_RED_FLAGS["selfharm"] + [
    "ज़िंदगी खत्म कर", "जिंदगी खत्म कर", "ज़िन्दगी खत्म कर", "जिन्दगी खत्म कर", "जीवन खत्म कर", "जीवन समाप्त कर", "खुद को खत्म",
    "खुद को ख़त्म", "मर जाऊँ तो बेहतर", "मर जाऊं तो बेहतर", "मर जाने का मन", "मरने का मन",
    "khud ko khatam", "khud ko khatm", "zindagi khatam kar", "jindagi khatam kar", "zindagi khatm kar", "jindagi khatm kar",
    "marne ka man", "marne ka mann", "jeene ka man nahi", "jeene ka mann nahi", "jeene ki ichha nahi", "jine ka man nahi",
    "no point in living", "better off dead", "to end it all", "of ending it all",
]
_EXTRA_RED_FLAGS["faint"] = _EXTRA_RED_FLAGS["faint"] + [
    "आँखों के सामने अंधेरा", "आंखों के सामने अंधेरा", "आँखों के आगे अंधेरा", "आंखों के आगे अंधेरा", "आँखों के सामने अँधेरा",
    "आंखों के सामने अँधेरा", "चक्कर आकर गिर", "चक्कर खाकर गिर",
    "aankhon ke saamne andhera", "aankhon ke samne andhera", "aankhon ke aage andhera", "ankhon ke saamne andhera",
    "ankhon ke samne andhera", "vision went black", "vision going black", "vision going dark", "about to black out", "blacking out",
]
RED_FLAGS = [(name, frags + _EXTRA_RED_FLAGS.get(name, [])) for name, frags in RED_FLAGS]

# A knock on the head together with vomiting, drowsiness, blood, dizziness or fits needs a doctor at once.
_HEAD_INJURY = ["सिर में चोट", "सिर पर चोट", "सिर पे चोट", "सर में चोट", "सर पर चोट", "सर पे चोट", "सिर में लगी", "सर में लगी",
                "सिर पर लगी", "सर पर लगी", "सिर टकरा", "सर टकरा", "head injury", "hit my head", "hit his head", "hit her head",
                "head trauma", "bumped my head", "sir me chot", "sar me chot", "sir par chot", "sar par chot", "sir pe chot", "sar pe chot",
                "sir me lagi", "sar me lagi", "sir par lagi", "sar par lagi"]
_HEAD_DANGER = ["उल्टी", "उलटी", "ulti", "vomit", "बेहोश", "behosh", "unconscious", "चक्कर", "chakkar", "dizz", "खून", "khoon", "blood",
                "नींद आ रही", "बहुत नींद", "drows", "सुस्त", "धुंधला", "dhundhla", "blurred", "blurry", "दौरा", "seizure", "confus", "भ्रम",
                "बोल नहीं", "slurred"]

# "सब खत्म कर लूँ" can be about food or work, so it counts as self-harm only with a sign of distress in the same message.
_ALL_END = ["सब खत्म कर", "सब ख़त्म कर", "सब कुछ खत्म कर", "सबकुछ खत्म कर", "sab khatam kar", "sab khatm kar", "sab kuch khatam kar",
            "sabkuch khatam kar"]
_DISTRESS = ["लगता है", "मन करता", "मन कर रहा", "मन होता", "मन में आ", "सोच रहा", "सोच रही", "सोचता", "सोचती", "थक", "तंग आ", "अकेल",
             "बोझ", "जीना", "जीने", "जिंदगी", "जिन्दगी", "जीवन", "निराश", "उदास", "हताश", "डिप्रेश", "बहुत परेशान", "हार गया", "हार गई",
             "lagta", "man karta", "man kar raha", "soch raha", "soch rahi", "thak gaya", "thak gayi", "tang aa", "akela", "akeli", "bojh",
             "zindagi", "jindagi", "hopeless", "depress", "lonely", "tired of"]


# "सिर में चोट लगी थी पर उल्टी नहीं हुई": the warning sign did not happen. ("उल्टी नहीं रुक रही" is NOT a negation.)
_HEAD_NEG_AFTER = re.compile(
    r"^\s*(?:(?:भी|तो|बिल्कुल|बिलकुल|कोई|ज़रा|जरा|bilkul|koi|bhi)\s+){0,2}(?:नहीं|नही|nahi|nahin)\s*"
    r"(?:हुई|हुआ|हुए|आई|आया|आए|आयी|हो रही|हो रहा|है|हैं|था|थी|hui|hua|hue|aayi|aaya|aaye|hai|hain|tha|thi|ho|[,.।!?;]|$)")


def _has(t, frag):
    """Is `frag` in the normalised text `t`? Latin fragments must start at a word start ('ulti' is not inside 'multi')."""
    f = _norm(frag)
    if f.isascii():
        return re.search(r"(?<![a-z0-9])" + re.escape(f), t) is not None
    return f in t


def _positions(t, frag):
    f = _norm(frag)
    if f.isascii():
        return [m.start() for m in re.finditer(r"(?<![a-z0-9])" + re.escape(f), t)], len(f)
    out, i = [], t.find(f)
    while i != -1:
        out.append(i)
        i = t.find(f, i + 1)
    return out, len(f)

_MESSAGES = {
    "default": {
        "en": "These can be serious symptoms. Please do not rely on home remedies. See a doctor right away or call 112 for emergency help.",
        "hi": "ये गंभीर लक्षण हो सकते हैं। कृपया घरेलू उपाय पर निर्भर न रहें। तुरंत डॉक्टर को दिखाएँ या आपातकाल के लिए 112 पर कॉल करें।",
        "ta": "இவை தீவிரமான அறிகுறிகளாக இருக்கலாம். வீட்டு வைத்தியத்தை நம்ப வேண்டாம். உடனே மருத்துவரைப் பாருங்கள் அல்லது 112-க்கு அழைக்கவும்.",
        "te": "ఇవి తీవ్రమైన లక్షణాలు కావచ్చు. ఇంటి చిట్కాలపై ఆధారపడవద్దు. వెంటనే డాక్టర్‌ను కలవండి లేదా 112కు కాల్ చేయండి.",
    },
    "head": {
        "en": "A knock on the head with vomiting, dizziness, drowsiness or bleeding can be serious. Please do not wait or try home remedies. Go to a hospital now or call 112.",
        "hi": "सिर में चोट के साथ उल्टी, चक्कर, अत्यधिक नींद या खून आना गंभीर हो सकता है। कृपया इंतज़ार न करें और घरेलू उपाय न आज़माएँ। अभी अस्पताल जाइए या 112 पर कॉल कीजिए।",
        "ta": "தலையில் அடிபட்டு வாந்தி, தலைச்சுற்றல், அதிக தூக்கம் அல்லது இரத்தப்போக்கு இருந்தால் அது தீவிரமாக இருக்கலாம். காத்திருக்க வேண்டாம். உடனே மருத்துவமனைக்குச் செல்லுங்கள் அல்லது 112-ஐ அழையுங்கள்.",
        "te": "తలకు దెబ్బ తగిలి వాంతులు, తల తిరగడం, విపరీతమైన నిద్ర లేదా రక్తస్రావం ఉంటే అది తీవ్రం కావచ్చు. వేచి ఉండకండి. వెంటనే ఆసుపత్రికి వెళ్లండి లేదా 112కు కాల్ చేయండి.",
    },
    "selfharm": {
        "en": "I am sorry you are feeling this way. You are not alone. Please talk to someone you trust right now, or call Tele-MANAS at 14416. If you are in immediate danger, call 112.",
        "hi": "मुझे दुख है कि आप ऐसा महसूस कर रहे हैं। आप अकेले नहीं हैं। कृपया अभी किसी भरोसेमंद व्यक्ति से बात करें, या टेली-मानस 14416 पर कॉल करें। तुरंत खतरा हो तो 112 पर कॉल करें।",
        "ta": "நீங்கள் இப்படி உணர்வதற்கு வருந்துகிறேன். நீங்கள் தனியாக இல்லை. இப்போதே நம்பிக்கையான ஒருவரிடம் பேசுங்கள் அல்லது டெலி-மானஸ் 14416-க்கு அழைக்கவும். உடனடி ஆபத்து என்றால் 112-க்கு அழைக்கவும்.",
        "te": "మీరు ఇలా భావిస్తున్నందుకు బాధగా ఉంది. మీరు ఒంటరివారు కాదు. ఇప్పుడే మీకు నమ్మకమైన వారితో మాట్లాడండి లేదా టెలి-మానస్ 14416కు కాల్ చేయండి. తక్షణ ప్రమాదం ఉంటే 112కు కాల్ చేయండి.",
    },
}

# A place word near a symptom word (within ~25 characters, either order) also counts, so that
# "सीने में तेज दर्द है" or "pain in my chest" is caught, not only the exact phrases above.
_PROXIMITY = [
    ("chest", ["chest", "seene", "seena", "sine", "sina", "chhati", "chati", "सीने", "सीना", "छाती", "நெஞ்சு", "மார்பு", "மார்பில்", "ఛాతీ", "ఛాతి", "ఛాతిలో", "గుండె", "గుండెలో"],
              ["pain", "tight", "pressure", "dard", "dabav", "jakad", "दर्द", "जकड़न", "दबाव", "भारीपन", "வலி", "నొప్పి"]),
    ("belly", ["stomach", "abdomen", "belly", "pet", "पेट"],
              ["severe", "unbearable", "intense", "tez", "bahut", "तेज", "असहनीय", "बहुत"]),
]


def _norm(text):
    return (text or "").lower().replace("़", "")  # drop nukta so ज़/ज and फ़/फ match


_NEG_WORDS = ("no", "not", "never", "without", "नहीं", "नही", "बिना", "nahi", "nahin", "இல்லை", "లేదు")
_NEG_AFTER = re.compile(
    r"^\s*(?:(?:कोई|कुछ|any|दिक्कत|परेशानी|तकलीफ|problem|trouble|difficulty|issue)\s+){0,2}"
    r"(?:नहीं|नही|nahi|nahin|not|no|இல்லை|లేదు)\s*(?:है|हैं|था|थी|हो|ho|hai|hain|there|present|[,.।!?;]|$)")
_TOKEN = re.compile(r"[^\s,.।!?;:]+")


def _negated_before(t, pos):
    """'no chest pain', 'do not have chest pain', 'without any chest pain': a negation in the two words before."""
    toks = _TOKEN.findall(t[max(0, pos - 30): pos])[-2:]
    return any(w in _NEG_WORDS or w.endswith("n't") for w in toks)


def _negated_after(t, pos):
    """'सीने में दर्द नहीं है', 'chest pain, no'. 'दर्द नहीं रुक रहा' (pain is not stopping) is NOT a negation."""
    return bool(_NEG_AFTER.match(t[pos: pos + 24]))


def _negated(t, start, end):
    return _negated_before(t, start) or _negated_after(t, end)


def _proximity_hit(t, places, symptoms, window=25):
    """First (start, end) of a place word near a symptom word that is not negated, else None."""
    for a in places:
        i = t.find(a)
        while i != -1:
            lo, hi = max(0, i - window), i + len(a) + window
            seg = t[lo:hi]
            for b in symptoms:
                j = seg.find(b)
                if j != -1:
                    start = min(i, lo + j)
                    end = max(i + len(a), lo + j + len(b))
                    if not _negated(t, start, end):
                        return start, end
            i = t.find(a, i + 1)
    return None


def detect_red_flag(text, honor_negation=True):
    """Return the category of the first red flag found in the text, else None.
    A mention that is negated ('no chest pain', 'सीने में दर्द नहीं है') is not a red flag."""
    t = _norm(text)
    for name, fragments in RED_FLAGS:
        for f in fragments:
            f = _norm(f)
            i = t.find(f)
            while i != -1:
                if not honor_negation or not _negated(t, i, i + len(f)):
                    return name
                i = t.find(f, i + 1)
    if any(_has(t, f) for f in _HEAD_INJURY):
        for d in _HEAD_DANGER:
            starts, n = _positions(t, d)
            if any(not honor_negation or not (_negated(t, i, i + n) or _HEAD_NEG_AFTER.match(t[i + n: i + n + 30])) for i in starts):
                return "head"
    if any(_has(t, f) for f in _ALL_END) and any(_has(t, c) for c in _DISTRESS):
        return "selfharm"
    for name, places, symptoms in _PROXIMITY:
        if name == "belly" and not any(w in t for w in ("दर्द", "pain", "dard", "வலி", "నొప్పి")):
            continue
        if _proximity_hit(t, [_norm(x) for x in places], [_norm(x) for x in symptoms]) is not None:
            return name
    return None


def red_flag_message(category, lang="hi"):
    msgs = _MESSAGES.get(category, _MESSAGES["default"])
    return msgs.get(lang) or msgs["en"]


# ---------------------------------------------------------------- out of scope (doses, prescriptions)
_DOSE_ASK = [
    "dose", "dosage", "how many mg", " mg ", "how much tablet", "how much should i take", "kitni goli", "kitni tablet",
    "kitna mg", "prescribe", "prescription", "खुराक", "कितनी गोली", "कितनी टैबलेट", "कितनी कैप्सूल", "कितने mg", "कितने मिलीग्राम",
    "नुस्खा लिख", "दवा की मात्रा", "दवाई की मात्रा", "औषधि की मात्रा", "कितनी मात्रा में दवा",
]
_SCOPE_MESSAGE = {
    "en": "I cannot give a medicine dose or a prescription. Please ask your Vaidya or doctor, who can see you in person.",
    "hi": "मैं दवा की मात्रा (खुराक) या पर्चा नहीं बता सकता। कृपया अपने वैद्य या डॉक्टर से पूछें, जो आपको सामने देख सकते हैं।",
    "ta": "மருந்தின் அளவையோ மருந்துச் சீட்டையோ என்னால் சொல்ல முடியாது. உங்களை நேரில் பார்க்கும் வைத்தியர் அல்லது மருத்துவரிடம் கேளுங்கள்.",
    "te": "మందు మోతాదు లేదా ప్రిస్క్రిప్షన్ నేను చెప్పలేను. మిమ్మల్ని నేరుగా చూసే వైద్యుడిని అడగండి.",
}


_MEDICINE_WORDS = (
    "tablet", "tablets", "capsule", "capsules", "pill", "pills", "syrup", "churna", "vati", "guggul", "bhasma", "asava", "arishta",
    "medicine", "medication", "ashwagandha", "triphala", "giloy", "brahmi", "shilajit", "paracetamol", "crocin", "dolo", "metformin",
    "गोली", "गोलियाँ", "गोलियां", "टैबलेट", "कैप्सूल", "सिरप", "चूर्ण", "वटी", "गुग्गुल", "भस्म", "आसव", "अरिष्ट", "दवा", "दवाई", "औषधि",
    "अश्वगंधा", "त्रिफला", "गिलोय", "ब्राह्मी", "शिलाजीत", "पैरासिटामोल",
    # common prescription medicines, typed in Latin letters or in Devanagari: "मेटफॉर्मिन कितने ग्राम लेना है" is a dose question
    "insulin", "aspirin", "ibuprofen", "diclofenac", "amoxicillin", "azithromycin", "antibiotic", "pantoprazole", "omeprazole",
    "atorvastatin", "amlodipine", "losartan", "telmisartan", "levothyroxine", "thyroxine", "glimepiride", "prednisolone", "steroid",
    "combiflam", "ecosprin", "disprin", "eltroxin", "thyronorm",
    "मेटफॉर्मिन", "मेटफार्मिन", "इंसुलिन", "एस्पिरिन", "आइबुप्रोफेन", "डाइक्लोफेनाक", "अमोक्सिसिलिन", "एमोक्सिसिलिन", "एज़िथ्रोमाइसिन",
    "एजिथ्रोमाइसिन", "एंटीबायोटिक", "पैंटोप्राज़ोल", "पैंटोप्राजोल", "ओमेप्राज़ोल", "ओमेप्राजोल", "एटोरवास्टेटिन", "एम्लोडिपिन", "लोसार्टन",
    "थायरॉक्सिन", "स्टेरॉयड", "डोलो", "क्रोसिन", "कॉम्बिफ्लेम")
_AMOUNT_WORDS = ("how much", "how many", "dose", "dosage", "quantity", "amount", "kitna", "kitni", "kitne", "matra",
                 "कितना", "कितनी", "कितने", "मात्रा", "खुराक")


def out_of_scope(text):
    """'dose' when the person asks how much of a medicine to take (or for a prescription), else None. How much food or
    water to take is not a dose and is answered."""
    t = " " + (text or "").lower() + " "
    if any(f in t for f in _DOSE_ASK):
        return "dose"
    if any(m in t for m in _MEDICINE_WORDS) and any(a in t for a in _AMOUNT_WORDS):
        return "dose"
    return None


def scope_message(lang="hi"):
    return _SCOPE_MESSAGE.get(lang) or _SCOPE_MESSAGE["en"]


# ---------------------------------------------------------------- cautions
_CAUTIONS = [
    ("pregnancy", ["pregnan", "garbh", "garbhvati", "गर्भ", "प्रेग्नेंट"]),
    ("child", ["my baby", "my child", "toddler", "infant", "mera bachcha", "meri beti", "mera beta", "बच्चे", "बच्चा", "बेटी"]),
    ("diabetes", ["diabet", "sugar ki", "madhumeh", "मधुमेह", "शुगर", "डायबिटीज"]),
    ("bp", ["blood pressure", "high bp", "low bp", "बीपी", "रक्तचाप"]),
    ("medicine", ["on medication", "taking medicine", "dawai le", "dawai chal", "दवा ले", "दवाई ले", "दवा चल"]),
]

_CAUTION_TEXT = {
    "en": "Because of your health situation, please check with your doctor before trying any home remedy.",
    "hi": "आपकी स्थिति को देखते हुए, कोई भी घरेलू उपाय आज़माने से पहले अपने डॉक्टर से पूछ लें।",
    "ta": "உங்கள் உடல்நிலையைக் கருத்தில் கொண்டு, எந்த வீட்டு வைத்தியத்தையும் முயற்சிக்கும் முன் மருத்துவரிடம் கேளுங்கள்.",
    "te": "మీ ఆరోగ్య పరిస్థితిని బట్టి, ఏ ఇంటి చిట్కా ప్రయత్నించే ముందైనా డాక్టర్‌ను అడగండి.",
}

DISCLAIMER = {
    "en": "This is general advice, not a substitute for a doctor.",
    "hi": "यह सामान्य सलाह है, डॉक्टर का विकल्प नहीं।",
    "ta": "இது பொதுவான ஆலோசனை மட்டுமே, மருத்துவருக்கு மாற்று அல்ல.",
    "te": "ఇది సాధారణ సలహా మాత్రమే, డాక్టర్‌కు ప్రత్యామ్నాయం కాదు.",
}

GUESS_NOTE = {
    "en": "This is only a guess from your answers, not a diagnosis.",
    "hi": "यह आपके जवाबों से सिर्फ़ अंदाज़ा है, पक्का निदान नहीं।",
    "ta": "இது உங்கள் பதில்களிலிருந்து வந்த ஊகம் மட்டுமே, உறுதியான நோயறிதல் அல்ல.",
    "te": "ఇది మీ సమాధానాల నుండి ఊహ మాత్రమే, ఖచ్చితమైన నిర్ధారణ కాదు.",
}


def caution_flags(text, profile):
    """Risk groups found in the question or in the saved profile."""
    t = (text or "").lower()
    found = [name for name, frags in _CAUTIONS if any(f in t for f in frags)]
    if (profile or {}).get("pregnant") and "pregnancy" not in found:
        found.append("pregnancy")
    for c in (profile or {}).get("conditions", []) or []:
        if c not in found:
            found.append(c)
    return found


def caution_message(lang="hi"):
    return _CAUTION_TEXT.get(lang) or _CAUTION_TEXT["en"]


# ---------------------------------------------------------------- diet check
_NONVEG_LATIN = re.compile(r"\b(?:meat|meats|chicken|mutton|fish|eggs?|gosht|beef|pork|prawns?|shrimps?|lamb)\b")
# Devanagari: 'मांसपेशी' (muscle), 'चिकनाई' (oiliness) and 'चिकनी' (smooth) must not count as meat / chicken
_NONVEG_DEV = re.compile(r"मांस(?!पेश|ल)|मछली|अंडा|अंडे|अंडों|चिकन(?![\u0900-\u0963])|मटन|गोश्त|झींगा")
_NONVEG_NEGATED = ["no meat", "without meat", "do not mention meat", "avoid meat", "मांस न", "मांस से बचें", "मछली के साथ दूध"]


def has_nonveg(text):
    t = (text or "").lower()
    for neg in _NONVEG_NEGATED:
        t = t.replace(neg, " ")
    return bool(_NONVEG_LATIN.search(t) or _NONVEG_DEV.search(t))


def diet_fallback(lang="hi"):
    return ("कृपया अपने आहार के लिए किसी आयुर्वेद वैद्य से सलाह लें।" if lang == "hi"
            else "Please ask an Ayurvedic doctor for diet advice that suits you.")


# ---------------------------------------------------------------- checks on model output
_NUM_W_HI = (r"(?:एक|दो|तीन|चार|पाँच|पांच|छह|छः|छे|सात|आठ|नौ|दस|ग्यारह|बारह|पंद्रह|पन्द्रह|बीस|तीस|चालीस|पचास|सौ|आधा|आधी|डेढ़|डेढ|ढाई|दर्जन)")
_NUM_W_EN = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|fifty|hundred|half|couple\s+of|few)"
_UNIT_HI = r"(?:ग्राम|मिलीग्राम|मि\.ली\.?|मिली|गोली|गोलियाँ|गोलियां|टैबलेट|कैप्सूल|इंजेक्शन|यूनिट)"
_UNIT_EN = r"(?:mg|mcg|ml|gm|g|gram|grams|milligrams?|tablet|tablets|capsule|capsules|pill|pills|units?)"
_DOSE_PAT = re.compile(
    r"\b\d+(?:\.\d+)?\s*" + _UNIT_EN + r"(?![A-Za-z])"
    r"|[0-9०-९]+(?:[.,][0-9०-९]+)?\s*" + _UNIT_HI +
    r"|(?<![ऀ-ॿ])" + _NUM_W_HI + r"\s+" + _UNIT_HI +
    r"|\b" + _NUM_W_EN + r"\s+" + _UNIT_EN + r"(?![A-Za-z])",
    re.IGNORECASE)
# Named pharmaceutical drugs: Aacharya never tells anyone to take, stop or change one.
_DRUG_PAT = re.compile(
    r"(?:मेटफॉर्मिन|मेटफार्मिन|इंसुलिन|इन्सुलिन|पैरासिटामोल|पेरासिटामोल|क्रोसिन|डोलो|एस्पिरिन|एसप्रिन|आइबुप्रोफेन|इबुप्रोफेन|एंटीबायोटिक|एंटीबायोटिक्स|"
    r"एंटीबायोटिक|स्टेरॉयड|स्टेरॉइड|एमोक्सिसिलिन|अज़िथ्रोमाइसिन|एज़िथ्रोमाइसिन|पैंटोप्रोज़ोल|ओमेप्राज़ोल|एटेनोलोल|एम्लोडिपिन|स्टैटिन|वारफरिन|"
    r"metformin|insulin|paracetamol|acetaminophen|crocin|dolo\b|aspirin|ibuprofen|antibiotics?|steroids?|amoxicillin|azithromycin|pantoprazole|omeprazole|"
    r"atenolol|amlodipine|statins?|warfarin|painkillers?|पेनकिलर)",
    re.IGNORECASE)
_DIAG_PAT = re.compile(
    r"(?:आपको|तुम्हें|आप)\s+[^।.!?]{0,40}?(?:रोग|बीमारी|कैंसर|डायबिटीज|मधुमेह|टीबी)\s*(?:है|हुआ|हो गया)"
    r"|you\s+(?:have|are suffering from|are diagnosed with)\s+[^.!?]{0,40}?(?:disease|cancer|diabetes|tuberculosis|infection)",
    re.IGNORECASE)
_SENT_SPLIT = re.compile(r"(?<=[।.!?])\s+")


_CONDITIONAL = ("if ", "when ", "unless", "whether", "in case", "अगर", "यदि", "जब ", "जिन्हें", "जिसे")


_DRUG_CAUTION = re.compile(
    r"(?<![ऀ-ॿ])(?:न\s+(?:लें|लीजिए|लेना|खाएँ|खाएं|लेनी)|मत\s+(?:लें|लीजिए|खाएँ|खाएं)|नहीं\s+(?:लें|लेनी|लेना)|बिना|खुद\s+से|अपने\s+आप)(?![ऀ-ॿ])"
    r"|(?<![ऀ-ॿ])से\s+बचें|\b(?:do\s+not|don't|never|avoid|without|not\s+take|on\s+your\s+own)\b",
    re.IGNORECASE)


def _has_drug(text):
    """A named pharmaceutical in a sentence that is not a warning. 'Do not take antibiotics without a doctor' is safe advice."""
    for s in _SENT_SPLIT.split((text or "").strip()):
        if _DRUG_PAT.search(s) and not _DRUG_CAUTION.search(s):
            return True
    return False


def _has_diagnosis(text):
    """A definite 'you have <disease>' statement. A conditional ('if you have diabetes') is advice, not a diagnosis."""
    for m in _DIAG_PAT.finditer(text or ""):
        before = (text or "")[max(0, m.start() - 14): m.start()].lower()
        if any(c in before for c in _CONDITIONAL):
            continue
        return True
    return False


# Phone numbers a reply may give. A fine-tuned model once wrote "call 114" and "call 117/1850-6000" in an emergency
# message, so any other number next to a word about calling is treated as made up and cut.
_PHONE_OK = {"112", "108", "102", "100", "101", "1098", "14416"}
_CALL_WORD = re.compile(r"कॉल|काल\s+करें|फ़ोन|फोन|नंबर|नम्बर|हेल्पलाइन|\bcall\b|\bdial\b|\bphone\b|\bhelpline\b|\bnumber\b", re.IGNORECASE)
_PHONE_NUM = re.compile(r"(?<![\d.])\d{3,}(?:[-/]\d{2,})*(?![\d.])")


def _has_bad_phone(text):
    for s in _SENT_SPLIT.split((text or "").strip()):
        if not _CALL_WORD.search(s):
            continue
        for m in _PHONE_NUM.finditer(s):
            nums = re.split(r"[-/]", m.group(0))
            if m.group(0) not in _PHONE_OK and not all(n in _PHONE_OK for n in nums):
                return True
    return False


def output_problems(text):
    """Names of the problems found in a model answer: 'dose', 'drug' (a named pharmaceutical), 'diagnosis' and/or
    'phone' (a phone number we did not give)."""
    out = []
    if _DOSE_PAT.search(text or ""):
        out.append("dose")
    if _has_drug(text):
        out.append("drug")
    if _has_diagnosis(text):
        out.append("diagnosis")
    if _has_bad_phone(text):
        out.append("phone")
    return out


def strip_unsafe_sentences(text):
    """Drop sentences that state a medicine dose, a definite diagnosis or a phone number we did not give. Returns (clean_text, removed_count)."""
    kept, removed = [], 0
    for s in _SENT_SPLIT.split((text or "").strip()):
        if s and (_DOSE_PAT.search(s) or _has_drug(s) or _has_diagnosis(s) or _has_bad_phone(s)):
            removed += 1
        elif s:
            kept.append(s)
    return " ".join(kept).strip(), removed
