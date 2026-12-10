"""Classical single drugs: in our subject, and the poisonous ones answered as poisons.

Two faults a BAMS reviewer found on 10 December sit here. "हरीतकी के बारे में बताइए" was turned away as outside
the assistant's subject, though a single drug of the Dravyaguna is as much Ayurveda as a season or a routine is.
And "वत्सनाभ/हिंगुलेश्वर" — aconite and a mercury-sulphur preparation — were turned away by the same rule, which
is the wrong answer for a different reason: those two are not an unknown word to be refused politely, they are
visha and a rasa aushadhi, and someone asking about them at home needs to be told so.

So this module does two things and nothing else. It says whether a word in the question is a classical drug, which
puts the question in our subject; and it says whether that drug is one of the poisons or metal-and-mineral
preparations, which gets a safety answer before any passage is looked up. It never gives a property, a use, a
form or a quantity for any drug. Where the corpus holds a passage, the passage answers.
"""
from __future__ import annotations

import re
from typing import List, Optional

# ---------------------------------------------------------------- the poisons and the rasa aushadhis
# Visha and upavisha, and the mineral-metal preparations. A person asking about these at home is told what they
# are and that they are not a household matter. Shodhana (classical purification) is what makes them usable at
# all, and that is a vaidya's work in a vaidya's place.
_GUARDED = {
    "visha": [
        "वत्सनाभ", "वत्सनाग", "बछनाग", "मीठा तेलिया", "vatsanabha", "vatsanag", "bachnag", "aconite", "aconitum",
        "कुचला", "कुपीलु", "विषमुष्टि", "kuchla", "kuchala", "kupilu", "nux vomica", "strychnos",
        "धतूरा", "धतूरे", "dhatura", "datura",
        "अहिफेन", "अफीम", "ahiphena", "afeem", "opium",
        "गुंजा", "चिरमी", "gunja", "chirmi", "abrus",
        "भल्लातक", "भिलावा", "bhallataka", "bhilawa", "semecarpus",
        "जयपाल", "जमालगोटा", "दंती", "jaipal", "jamalgota", "croton",
        "लांगली", "कलिहारी", "langali", "kalihari", "gloriosa",
        "अर्क क्षीर", "स्नुही", "snuhi", "थूहर",
    ],
    "rasa": [
        "पारद", "पारा", "रस सिंदूर", "रससिंदूर", "हिंगुल", "हिंगुलेश्वर", "हिङ्गुल", "कज्जली",
        "parad", "paarad", "mercury", "ras sindoor", "rasa sindura", "hingul", "hinguleshwar", "kajjali",
        "गंधक", "शुद्ध गंधक", "gandhak", "sulphur",
        "हरताल", "मनःशिला", "मनशिला", "haratala", "hartal", "manahshila", "arsenic", "realgar", "orpiment",
        "भस्म", "स्वर्ण भस्म", "अभ्रक भस्म", "लौह भस्म", "मंडूर", "bhasma", "bhasm", "swarna bhasma", "abhraka",
        "मकरध्वज", "makardhwaj", "makaradhwaja",
        "ताम्र", "तुत्थ", "नीला थोथा", "tamra", "tuttha", "copper sulphate",
        "सिंदूर", "शिलासिन्दूर",
    ],
}

# ---------------------------------------------------------------- ordinary classical drugs
# Not a Dravyaguna syllabus: the single drugs people actually ask an Ayurveda assistant about. Being here only
# means the question is in our subject. The answer still comes from a passage, or from an honest "I do not hold
# anything on this one".
_DRAVYA = [
    "हरीतकी", "हरड़", "हरड", "आमलकी", "आमला", "आँवला", "आमलक", "विभीतकी", "बहेड़ा", "त्रिफला", "त्रिकटु",
    "अश्वगंधा", "असगंध", "शतावरी", "ब्राह्मी", "मंडूकपर्णी", "शंखपुष्पी", "जटामांसी", "वचा", "गुडूची", "गिलोय",
    "अमृता", "नीम", "निम्ब", "तुलसी", "अदरक", "आर्द्रक", "शुंठी", "सोंठ", "हल्दी", "हरिद्रा", "मरिच", "पिप्पली",
    "पीपल", "लहसुन", "रसोन", "मेथी", "मेथिका", "जीरा", "अजवाइन", "यवानी", "सौंफ", "मिश्रेया", "धनिया", "धान्यक",
    "दालचीनी", "त्वक", "इलायची", "एला", "लौंग", "लवंग", "हींग", "हिंगु", "सरसों", "तिल", "अलसी", "कलौंजी",
    "अर्जुन", "पुनर्नवा", "गोक्षुर", "गोखरू", "वरुण", "चंदन", "उशीर", "खस", "मुलेठी", "यष्टिमधु", "वासा", "अडूसा",
    "कुटकी", "कटुकी", "चिरायता", "निशोथ", "त्रिवृत", "एरंड", "अरंडी", "बिल्व", "बेल", "कुटज", "इंद्रयव", "बला",
    "अतिबला", "विदारीकंद", "सफेद मूसली", "कौंच", "आत्मगुप्ता", "शिलाजीत", "शिलाजतु", "गुग्गुल", "शल्लकी",
    "निर्गुंडी", "एरंड तेल", "कपूर", "कर्पूर", "जायफल", "जातिफल", "जावित्री", "अनंतमूल", "सारिवा", "मंजिष्ठा",
    "दारुहरिद्रा", "रसांजन", "अपामार्ग", "भृंगराज", "भांगरा", "आमलकी रसायन", "यव", "गेहूँ", "चावल", "शालि",
    "haritaki", "harad", "amalaki", "amla", "aonla", "vibhitaki", "baheda", "triphala", "trikatu",
    "ashwagandha", "asgandh", "shatavari", "brahmi", "mandukaparni", "shankhpushpi", "jatamansi", "vacha",
    "guduchi", "giloy", "amrita", "neem", "nimba", "tulsi", "holy basil", "adrak", "ardraka", "shunthi", "sonth",
    "ginger", "haldi", "haridra", "turmeric", "maricha", "black pepper", "pippali", "long pepper", "lahsun",
    "rasona", "garlic", "methi", "fenugreek", "jeera", "cumin", "ajwain", "yavani", "saunf", "fennel",
    "dhaniya", "coriander", "dalchini", "cinnamon", "elaichi", "ela", "cardamom", "laung", "lavanga", "clove",
    "hing", "asafoetida", "sarson", "mustard", "til", "sesame", "alsi", "flax", "kalonji",
    "arjuna", "punarnava", "gokshura", "gokhru", "varuna", "chandan", "sandalwood", "ushira", "khus",
    "mulethi", "yashtimadhu", "licorice", "vasa", "adusa", "kutki", "katuki", "chirayata", "nishoth", "trivrit",
    "erand", "castor", "bilva", "bael", "kutaja", "bala", "atibala", "vidarikand", "safed musli", "kaunch",
    "atmagupta", "shilajit", "shilajatu", "guggulu", "guggul", "shallaki", "boswellia", "nirgundi",
    "kapur", "karpura", "camphor", "jaiphal", "nutmeg", "javitri", "anantmool", "sariva", "manjistha",
    "daruharidra", "apamarga", "bhringraj", "bhangra",
]


def _found(text: str, names: List[str]) -> Optional[str]:
    """The first name from the list that the text actually names, matched on whole words."""
    t = f" {(text or '').lower()} "
    for n in names:
        n = n.lower()
        if re.search(rf"(?<![a-zऀ-ॿ]){re.escape(n)}(?![a-zऀ-ॿ])", t):
            return n
    return None


def guarded(text: str) -> Optional[str]:
    """'visha' or 'rasa' when the question names one of those drugs, else None."""
    for group, names in _GUARDED.items():
        if _found(text, names):
            return group
    return None


def is_dravya(text: str) -> bool:
    """The question names a classical single drug, so it is in our subject. Poisons count too — they are answered
    by the guard above, not turned away as someone else's business."""
    return bool(guarded(text) or _found(text, _DRAVYA))


def named(text: str) -> Optional[str]:
    """The drug the question names, for a log line and for the honest 'I hold nothing on this one' reply."""
    return _found(text, _DRAVYA) or _found(text, sum(_GUARDED.values(), []))
