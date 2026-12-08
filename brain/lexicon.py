"""
A small bilingual lexicon (Hindi / romanised Hindi / English) for common Ayurvedic terms.

It is used only to help retrieval: a Hindi question can then match an English passage and the other
way round. It never changes what the model says. Extend it freely.
Each canonical term maps to the spellings people use.
"""
CANONICAL = {
    "vata": ["वात", "वायु", "vata", "vaata", "vaat", "wind"],
    "pitta": ["पित्त", "pitta", "pit"],
    "kapha": ["कफ", "kapha", "kaph", "shleshma", "श्लेष्मा"],
    "tridosha": ["त्रिदोष", "tridosha", "tridosh", "dosha", "doshas", "दोष"],
    "prakriti": ["प्रकृति", "prakriti", "prakruti", "constitution"],
    "agni": ["अग्नि", "agni", "digestive fire", "jatharagni", "जठराग्नि"],
    "ama": ["आम", "ama", "toxins"],
    "ritucharya": ["ऋतुचर्या", "ritucharya", "rutucharya", "seasonal regimen", "seasonal"],
    "dinacharya": ["दिनचर्या", "dinacharya", "dincharya", "daily routine", "daily regimen"],
    "hemanta": ["हेमंत", "हेमन्त", "hemant", "hemanta", "early winter"],
    "shishira": ["शिशिर", "shishir", "shishira", "late winter"],
    "vasanta": ["वसंत", "वसन्त", "vasant", "vasanta", "spring"],
    "grishma": ["ग्रीष्म", "grishma", "summer", "garmi", "गर्मी"],
    "varsha": ["वर्षा", "varsha", "monsoon", "barsat", "बरसात"],
    "sharad": ["शरद", "शरद्", "sharad", "sharada", "autumn"],
    "winter": ["सर्दी", "सर्दियों", "सर्दियाँ", "ठंड", "sardi", "thand", "winter", "cold season"],
    "ahara": ["आहार", "aahar", "ahara", "diet", "food", "खाना", "भोजन", "khana", "bhojan"],
    "vihara": ["विहार", "vihar", "vihara", "lifestyle"],
    "nidra": ["निद्रा", "नींद", "nidra", "neend", "sleep"],
    "ushapana": ["उषःपान", "ushapana", "water in the morning"],
    "digestion": ["पाचन", "अपच", "digestion", "indigestion", "pachan", "apach"],
    "constipation": ["कब्ज", "कब्ज़", "constipation", "kabz", "vibandha", "विबंध"],
    "acidity": ["एसिडिटी", "अम्लपित्त", "acidity", "amlapitta", "heartburn"],
    "ghee": ["घी", "ghee", "ghrita", "घृत"],
    "milk": ["दूध", "doodh", "dudh", "milk", "दुग्ध"],
    "curd": ["दही", "dahi", "curd", "yogurt", "yoghurt"],
    "fish": ["मछली", "machhli", "machli", "fish"],
    "viruddha": ["विरुद्ध", "viruddha", "viruddh", "incompatible", "incompatible foods"],
    "turmeric": ["हल्दी", "haldi", "turmeric", "haridra", "हरिद्रा"],
    "ginger": ["अदरक", "adrak", "ginger", "shunthi", "सोंठ", "sonth", "ardraka"],
    "triphala": ["त्रिफला", "triphala"],
    "ashwagandha": ["अश्वगंधा", "ashwagandha", "ashvagandha"],
    "tulsi": ["तुलसी", "tulsi", "tulasi"],
    "cough": ["खांसी", "खाँसी", "khansi", "kasa", "cough", "कास"],
    "fever": ["बुखार", "bukhar", "jwara", "fever", "ज्वर"],
    "headache": ["सिरदर्द", "सिर दर्द", "sir dard", "headache", "shiroroga"],
    "oil massage": ["अभ्यंग", "abhyanga", "tel malish", "तेल मालिश", "oil massage"],
    "exercise": ["व्यायाम", "vyayama", "vyayam", "exercise"],
    "pregnancy": ["गर्भावस्था", "गर्भवती", "garbhini", "garbhavastha", "pregnancy", "pregnant"],
}

from .lexicon_extra import EXTRA, EXTRA_FORMS  # noqa: E402
CANONICAL.update(EXTRA)
for _canon, _forms in EXTRA_FORMS.items():
    _have = CANONICAL.setdefault(_canon, [])
    _have.extend(f for f in _forms if f not in _have)

_TERM_TO_CANON = {}
for canon, forms in CANONICAL.items():
    for f in forms:
        _TERM_TO_CANON[f.lower()] = canon


def canon_for(token: str):
    return _TERM_TO_CANON.get(token.lower())


_MULTIWORD = [(canon, f.lower()) for canon, forms in CANONICAL.items() for f in forms if " " in f]


def multiword_canons(tokens):
    """Canonical terms whose multi-word spelling ("digestive fire", "oil pulling") appears in the token sequence."""
    joined = " " + " ".join(t.lower() for t in tokens) + " "
    return [canon for canon, f in _MULTIWORD if (" " + f + " ") in joined]


def expand_query_tokens(tokens, all_tokens=None):
    """Add the canonical English term (and its spellings) for every token that has one. Multi-word spellings are looked
    for in `all_tokens` (the sentence with its filler words still in it, so "नींद नहीं आती" can match), else in `tokens`."""
    out = list(tokens)
    low = {t.lower() for t in tokens}
    for canon, forms in CANONICAL.items():
        for f in forms:
            f = f.lower()
            if " " not in f and f in low:
                out.append(canon)
                break
    out.extend(c for c in multiword_canons(all_tokens if all_tokens is not None else tokens) if c not in out)
    return out


# words that show a question is about health, food, routine or Ayurveda even when no passage matches
HEALTH_WORDS = {
    "बीमारी", "रोग", "दवा", "दवाई", "इलाज", "स्वास्थ्य", "सेहत", "लक्षण", "दर्द", "पेट", "सिर", "आयुर्वेद", "आयुर्वेदिक", "वैद्य", "वजन", "मोटापा",
    "health", "disease", "medicine", "cure", "symptom", "symptoms", "pain", "ayurveda", "ayurvedic", "vaidya", "weight", "healthy", "diet",
    "immunity", "रोगप्रतिरोधक", "इम्युनिटी", "digestion", "sleep", "stress", "wellness", "herb", "herbs", "जड़ी", "बूटी", "काढ़ा", "kadha",
    "ayurved", "dosha", "दोष", "swasthya", "sehat", "bimari", "dawai", "dawa", "ilaj",
}
# Conditions and body parts people ask about. Not all have a passage; the ones without get an honest, general answer
# ("I have no direct source") instead of being turned away as off-topic.
HEALTH_WORDS |= {
    "थायरॉइड", "थायराइड", "thyroid", "मधुमेह", "डायबिटीज", "शुगर", "diabetes", "sugar", "रक्तचाप", "बीपी", "bp", "कोलेस्ट्रॉल", "cholesterol",
    "पीसीओडी", "pcod", "pcos", "माइग्रेन", "migraine", "एसिडिटी", "अम्लपित्त", "acidity", "अस्थमा", "दमा", "asthma", "एलर्जी", "allergy", "गठिया", "arthritis",
    "जोड़ों", "जोड़", "घुटने", "कमर", "गर्दन", "कंधे", "त्वचा", "skin", "मुँहासे", "मुहांसे", "पिंपल", "pimple", "डैंड्रफ", "रूसी", "dandruff", "बाल", "बालों",
    "hair", "hairfall", "आँख", "आँखों", "आंखों", "eyes", "कान", "नाक", "दाँत", "दांत", "मसूड़े", "गला", "हृदय", "दिल", "heart", "किडनी", "गुर्दे", "kidney",
    "लीवर", "यकृत", "liver", "पथरी", "बवासीर", "piles", "संक्रमण", "इंफेक्शन", "infection", "सूजन", "थकान", "कमज़ोरी", "कमजोरी", "weakness", "भूख", "प्यास",
    "नींद", "पाचन", "गैस", "कब्ज", "कब्ज़", "दस्त", "उल्टी", "बुखार", "खाँसी", "खांसी", "सर्दी", "जुकाम", "चोट", "घाव", "पीरियड्स", "मासिक", "माहवारी",
    "प्रेग्नेंसी", "गर्भ", "गर्भावस्था", "फ्लू", "flu", "fever", "cough", "cold", "headache", "सिरदर्द", "ब्लड", "blood", "pressure", "cholestrol",
    "मोटापे", "वज़न", "वज़न", "पतला", "दुबला", "ताकत", "ताक़त", "शक्ति", "बल", "त्वचा", "रोग", "बीमारियाँ", "बीमारियां", "तनाव", "चिंता", "अवसाद", "उदासी",
}


# The same conditions typed in Latin letters, the way people speak Hindi into a phone ("ghutno me akdan", "gala kharab").
HEALTH_WORDS |= {
    "ghutno", "ghutne", "ghutnon", "jodon", "jodo", "akdan", "akadan", "jakdan", "thakan", "thakawat", "kamzori", "susti", "bhookh",
    "bhukh", "pyaas", "gala", "galaa", "kabz", "dard", "kamar", "gardan", "kandhe", "tvacha", "twacha", "khujli", "khujlee", "daane",
    "ulti", "chakkar", "bukhar", "zukam", "jukam", "sardi", "khansi", "neend", "pachan", "pachne", "peshab", "motapa", "bimar", "sehat",
    "tension", "acidity", "panchakarma", "panchkarma", "panchakarm",
}


def has_domain_word(tokens) -> bool:
    """True if any token is a health word or a term of the Ayurvedic lexicon."""
    toks = [t.lower() for t in tokens]
    return bool(set(toks) & HEALTH_WORDS) or any(canon_for(t) for t in toks)
