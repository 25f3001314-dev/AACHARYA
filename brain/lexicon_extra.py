"""More Ayurvedic and everyday terms (Hindi / romanised Hindi / English) so retrieval and routing can match them."""
EXTRA = {
    "back pain": ["कमर", "पीठ", "रीढ़", "spine", "कमर दर्द", "कमर में दर्द", "पीठ दर्द", "पीठ में दर्द", "kamar dard", "kamar", "back pain", "backache", "katishool", "कटिशूल"],
    "joint pain": ["जोड़ों का दर्द", "जोड़ों में दर्द", "जोड़ दर्द", "घुटने", "घुटनों", "गठिया", "gathiya", "joint pain", "knee pain",
                   "arthritis", "sandhivata", "संधिवात", "jodon", "ghutne"],
    "insomnia": ["अनिद्रा", "नींद नहीं", "नींद न आना", "neend nahi", "insomnia", "anidra", "sleeplessness"],
    "stress": ["तनाव", "चिंता", "टेंशन", "stress", "anxiety", "tension", "chinta", "mental"],
    "fatigue": ["थकान", "कमज़ोरी", "कमजोरी", "weakness", "fatigue", "thakan", "kamzori", "tired"],
    "gas": ["गैस", "पेट फूलना", "अफारा", "gas", "bloating", "aphara", "adhmana", "आध्मान"],
    "loose motions": ["दस्त", "पतला मल", "loose motion", "loose motions", "diarrhea", "diarrhoea", "dast", "atisara", "अतिसार"],
    "sore throat": ["गला दर्द", "गले में दर्द", "गला खराब", "गले में खराश", "sore throat", "gale mein dard", "kharash"],
    "cold": ["जुकाम", "सर्दी-जुकाम", "नज़ला", "नजला", "nazla", "zukam", "zukaam", "cold", "pratishyaya", "प्रतिश्याय"],
    "dizziness": ["चक्कर", "dizziness", "dizzy", "chakkar", "bhrama", "भ्रम"],
    "appetite": ["भूख नहीं", "भूख कम", "bhookh nahi", "bhukh nahi", "low appetite", "aruchi", "अरुचि"],
    "skin": ["त्वचा", "खुजली", "skin", "itching", "khujli", "kandu"],
    "yoga": ["योग", "योगासन", "yoga", "आसन", "asana", "प्राणायाम", "pranayama"],
    "walk": ["टहलना", "सैर", "walk", "walking", "tahalna"],
    "elderly": ["बुज़ुर्ग", "बुजुर्ग", "वृद्ध", "बुढ़ापा", "elderly", "old age", "senior", "vriddha"],
    "water": ["पानी", "जल", "water", "paani", "jal"],
    "breath": ["साँस", "सांस", "प्राण", "saans", "breath", "breathing"],
    "heart": ["हृदय", "दिल", "हार्ट", "heart", "hridaya"],
    "eyes": ["आँख", "आंख", "आंखें", "नेत्र", "eyes", "eye", "aankh"],
    "hair": ["बाल", "hair", "baal", "केश"],
    "urine": ["पेशाब", "मूत्र", "urine", "peshab", "mutra"],
    "blood pressure": ["बीपी", "रक्तचाप", "blood pressure", "bp", "उच्च रक्तचाप"],
    "diabetes": ["मधुमेह", "डायबिटीज", "शुगर", "diabetes", "sugar", "madhumeh"],
    "honey": ["शहद", "honey", "madhu", "मधु"],
    "jaggery": ["गुड़", "gud", "jaggery"],
    "cumin": ["जीरा", "jeera", "cumin"],
    "fennel": ["सौंफ", "saunf", "fennel"],
    "ajwain": ["अजवाइन", "ajwain", "carom"],
    "amla": ["आँवला", "आंवला", "amla", "amalaki", "आमलकी"],
    "tulsi kadha": ["काढ़ा", "kadha", "kashaya", "क्वाथ"],
    "massage": ["मालिश", "malish", "massage", "abhyanga"],
    "morning": ["सुबह", "प्रातः", "subah", "morning", "brahma muhurta", "ब्रह्म मुहूर्त"],
    "night": ["रात", "रात्रि", "raat", "night", "dinner", "रात का खाना"],
    "meal": ["भोजन", "खाना", "meal", "lunch", "dinner", "breakfast", "naashta", "नाश्ता"],
}


# Extra spellings for terms that already exist in CANONICAL (they are appended to its list), plus a few new terms.
# Colloquial Hindi and romanised Hindi first: "जाड़े", "garmiyon", "baarish" are how people actually say it.
EXTRA_FORMS = {
    "ritucharya": ["ऋतु", "ऋतुएँ", "ऋतुएं", "ऋतुओं", "ritus", "seasons"],
    "winter": ["जाड़ा", "जाड़े", "जाड़ों", "जाड़ो", "jada", "jaada", "jade", "jaade", "jadon", "sardiyon", "sardiyan", "sardiyaan",
               "sardiyo", "सर्दियो", "ठंड का मौसम", "thand ka mausam"],
    "grishma": ["गर्मियों", "गरमी", "गरमियों", "garmiyon", "garmiyan", "garmiyo", "लू", "loo"],
    "varsha": ["बारिश", "बारिशों", "baarish", "barish", "baarishon", "barsaat", "बरसातों", "rain", "rainy", "rainy season"],
    "vasanta": ["basant", "बसंत ऋतु", "वसंत ऋतु"],
    "sharad": ["पतझड़", "patjhad"],
    "insomnia": ["नींद न आने", "नींद न आए", "नींद ना आए", "नींद नहीं आती", "नींद नहीं आ रही", "नींद नहीं आ रहा", "नींद न आती", "neend nahi aati",
                 "neend na aana", "neend nahi aa rahi", "can't sleep", "cannot sleep", "trouble sleeping", "unable to sleep"],
    "nidra": ["सोना", "सोने", "सोते", "sona", "sone", "sote", "sleeping", "nap", "napping"],
    "gas": ["pet phulna", "pet phulne", "pet phoolna", "पेट फूलने", "पेट फूल", "फूलना"],
    "curd": ["chaas", "chhaas", "chhach", "छाछ", "buttermilk", "takra", "तक्र"],
    "meal": ["खाएँ", "खाएं", "खायें", "खाये", "खाने", "खाते", "खाऊँ", "khayein", "khaye", "khayen", "khane", "khata", "khati", "khate"],
    "doctor": ["डॉक्टर", "डाक्टर", "doctor", "doctors", "physician", "चिकित्सक", "vaidya", "वैद्य"],
    "hospital": ["अस्पताल", "हॉस्पिटल", "hospital", "aspatal"],
    "bath": ["स्नान", "नहाना", "नहाने", "नहाएँ", "नहाएं", "nahana", "nahane", "nahaye", "bath", "bathing", "snana", "shower"],
    "oral care": ["गण्डूष", "गंडूष", "gandusha", "oil pulling", "कुल्ला", "kulla", "gargle", "gargling", "दातुन", "datun", "मंजन", "दाँत", "दांत",
                  "daant", "dant", "teeth", "जीभ", "jeebh", "tongue"],
    "drink": ["पीना", "पीने", "पीनी", "पीते", "पिएँ", "पीएँ", "पिएं", "पीएं", "पिये", "पियें", "peena", "peene", "pina", "piye", "piyen",
              "drink", "drinking"],
    "remedy": ["उपाय", "उपचार", "नुस्खा", "नुस्खे", "नुस्ख़े", "घरेलू", "gharelu", "upay", "upaay", "nuskha", "nuskhe", "remedy",
               "remedies", "home remedy", "home remedies", "home measures", "ilaj", "इलाज"],
    "taste": ["रस", "rasa", "swad", "स्वाद", "taste", "tastes", "षड्रस", "shadrasa", "six tastes"],
}


# Added after the first field test: Latin-letter spellings people type or speak, and Panchakarma, so these are routed as
# Ayurveda questions and never turned away as "outside my scope".
for _k, _v in {
    "joint pain": ["ghutno", "ghutnon", "ghutne", "jodo", "jodon", "akdan", "akadan", "jakdan", "अकड़न", "जकड़न", "stiffness", "stiff joints"],
    "panchakarma": ["पंचकर्म", "पञ्चकर्म", "panchakarma", "panchkarma", "panchakarm", "panchkarm"],
    "digestion": ["pachne", "pachta", "pachti", "hazma", "hajma", "ajeerna", "ajirna", "अजीर्ण"],
    "fatigue": ["thakawat", "susti", "सुस्ती"],
    "sore throat": ["gala", "galaa", "गला"],
    "skin": ["khujli", "khujlee", "खुजली", "daane", "दाने"],
    "appetite": ["bhookh", "bhukh", "भूख", "hunger", "appetite", "aruchi", "अरुचि"],
}.items():
    EXTRA_FORMS.setdefault(_k, []).extend(f for f in _v if f not in EXTRA_FORMS.get(_k, []))


# Added after the 110,000-question stress test (9 Dec 2026): words that sent real Ayurveda questions away with
# "this is outside my scope". Panchakarma procedures, classical concepts, and the Latin-letter spellings people
# actually type for everyday complaints.
for _k, _v in {
    "panchakarma": ["वमन", "विरेचन", "बस्ती", "वस्ति", "नस्य", "रक्तमोक्षण", "स्नेहन", "स्वेदन", "शिरोधारा", "vaman", "vamana", "virechan",
                    "virechana", "basti", "vasti", "nasya", "raktamokshana", "snehana", "swedana", "shirodhara", "shirodhra",
                    "पूर्वकर्म", "पश्चातकर्म", "purvakarma", "paschatkarma"],
    "ojas": ["ओज", "ओजस", "ओजस्", "ojas", "oja", "तेजस", "tejas", "प्राण", "prana", "व्याधिक्षमत्व", "vyadhikshamatva", "immunity", "रोग प्रतिरोधक"],
    "pranayama": ["कपालभाति", "कपालभांति", "kapalbhati", "kapalbhanti", "अनुलोम", "विलोम", "anulom", "vilom", "anulom vilom", "भस्त्रिका",
                  "bhastrika", "उज्जायी", "ujjayi", "शीतली", "sheetali", "भ्रामरी", "bhramari", "नाड़ी शोधन", "nadi shodhan"],
    "mouth ulcer": ["मुँह के छाले", "मुंह के छाले", "छाले", "muh ke chale", "muh me chale", "munh ke chhale", "mouth ulcer", "mouth ulcers",
                    "canker sore", "मुखपाक", "mukhpak"],
    "dandruff": ["रूसी", "रुसी", "डैंड्रफ", "rusi", "roosi", "dandruff", "डैंड्रफ़", "खुश्की", "khushki"],
    "piles": ["बवासीर", "अर्श", "पाइल्स", "bawaseer", "bavaseer", "bawasir", "arsha", "piles", "hemorrhoid", "hemorrhoids", "भगंदर"],
    "nosebleed": ["नकसीर", "नाक से खून", "naksir", "nakseer", "naak se khoon", "nosebleed", "nose bleed", "epistaxis"],
    "anaemia": ["खून की कमी", "रक्ताल्पता", "पांडु", "khoon ki kami", "khun ki kami", "anaemia", "anemia", "pandu", "haemoglobin", "hemoglobin"],
    "digestion": ["अपच", "apach", "apachan", "badhazmi", "बदहज़मी", "बदहजमी", "indigestion", "gas", "गैस", "एसिडिटी", "acidity", "अम्लपित्त",
                  "amlapitta", "पेट फूल", "pet phool", "bloating"],
    "acne": ["मुँहासे", "मुहासे", "मुंहासे", "कील", "muhase", "muhaase", "munhase", "pimple", "pimples", "acne", "युवान पिडिका", "yuvan pidika"],
    "swelling": ["सूजन", "पैरों में सूजन", "sujan", "soojan", "pairon mein sujan", "swelling", "swollen feet", "शोथ", "shotha", "edema", "oedema"],
    "energy": ["एनर्जी", "energy", "स्फूर्ति", "sphurti", "ताक़त", "ताकत", "takat", "taqat", "stamina", "बल", "strength", "चुस्ती", "chusti"],
    "hair fall": ["बाल झड़", "बाल गिर", "baal jhad", "bal jhadna", "hair fall", "hair loss", "खालित्य", "khalitya", "गंजापन", "ganjapan"],
    "eyes": ["आँखों में जलन", "आंखों में जलन", "ankhon mein jalan", "eye strain", "आँख", "आंख", "ankh", "aankh", "eyes", "नेत्र", "netra"],
    "obesity": ["मोटापा", "वजन कम", "वज़न कम", "motapa", "wajan kam", "vajan kam", "weight loss", "obesity", "स्थौल्य", "sthaulya"],
    "immunity": ["रोग प्रतिरोधक क्षमता", "इम्यूनिटी", "immunity", "immune", "प्रतिरक्षा", "pratiraksha"],
}.items():
    EXTRA_FORMS.setdefault(_k, []).extend(f for f in _v if f not in EXTRA_FORMS.get(_k, []))

# Everyday complaints the 110,000-question run showed being turned away as "outside my scope", mostly when asked in
# English. Being in scope does not mean we have a passage for them; it means the person gets an honest "I am not sure"
# instead of "that is not my subject".
for _k, _v in {
    "belching": ["डकार", "dakar", "belch", "belching", "burp", "burping", "उद्गार", "udgara"],
    "hiccups": ["हिचकी", "hichki", "hiccup", "hiccups", "hikka", "हिक्का"],
    "vomiting": ["उल्टी", "उलटी", "वमन", "ulti", "ultee", "vomit", "vomiting", "nausea", "जी मिचला", "ji michla", "मतली", "matli"],
    "anger": ["क्रोध", "गुस्सा", "krodh", "gussa", "anger", "irritability", "चिड़चिड़ा", "chidchida", "short temper"],
    "sinus": ["साइनस", "sinus", "sinusitis", "नाक बंद", "naak band", "blocked nose", "stuffy nose", "प्रतिश्याय", "pratishyaya"],
    "bleeding gums": ["मसूड़ों से खून", "मसूढ़ों से खून", "bleeding gums", "gum bleeding", "masudo se khoon", "masudon se khoon",
                      "masude", "masudon", "मसूड़े", "मसूड़ों", "gums", "gum", "दंत", "दाँत", "दांत", "daant", "teeth", "tooth"],
    "memory": ["याददाश्त", "स्मृति", "yaddasht", "smriti", "memory", "poor memory", "forgetful", "भूलने", "bhoolne", "concentration", "एकाग्रता"],
    "low mood": ["उदासी", "मन उदास", "udasi", "feeling low", "low mood", "sad", "दुखी", "dukhi", "मन नहीं लगता", "man nahi lagta"],
    "stress": ["तनाव", "चिंता", "tanav", "chinta", "stress", "anxiety", "worried", "घबराहट", "ghabrahat", "बेचैनी", "bechaini"],
    "mouth smell": ["मुँह की बदबू", "मुंह से बदबू", "मुँह से बदबू", "muh ki badbu", "munh ki badbu", "muh se badbu", "badbu", "बदबू",
                    "bad breath", "mouth smell", "halitosis", "मुखदुर्गंध", "मुख दुर्गंध"],
    "cracked heels": ["एड़ी फट", "edi phat", "cracked heels", "फटी एड़ियाँ", "पैर फट"],
    "sweating": ["पसीना", "pasina", "sweating", "excessive sweat", "अधिक पसीना"],
    "urination": ["पेशाब", "मूत्र", "peshab", "urine", "urination", "बार-बार पेशाब", "burning urination", "जलन पेशाब"],
    "menstrual": ["माहवारी", "पीरियड", "मासिक धर्म", "mahavari", "period", "periods", "menstrual", "रजोधर्म", "अनियमित माहवारी"],
}.items():
    EXTRA_FORMS.setdefault(_k, []).extend(f for f in _v if f not in EXTRA_FORMS.get(_k, []))

# ---------------------------------------------------------------------------------------------------------------
# How people actually type, when they type Hinglish
#
# A tester wrote "Khasi chal rhi he hath per bhi dukh rahe he or thodi sardi bhi he" and got "I do not know this
# for sure". The same sentence in Devanagari worked perfectly. The difference was spelling: "khansi" was known but
# "khasi" and "khaansi" were not, "sardi" resolved to the *season*, and "dard"/"dukh" were not words at all.
#
# Nobody checks a dictionary before typing a symptom into a chat box. Every spelling below is one a person could
# reasonably produce for the same word, including the ones that drop a nasal or double a vowel.
for _k, _v in {
    "cough": ["khaansi", "khasi", "khaasi", "khansee", "kaansi", "khaansee", "khhansi", "kkhansi"],
    "cold": ["sardi", "sardee", "sardi jukam", "jukam", "jukaam", "zukaam", "nazla", "nazala", "naak behna",
             "नज़ला", "नजला", "सर्दी जुकाम"],
    "fever": ["bukhaar", "bukhar", "buhkar", "bhukar", "taap", "ताप"],
    "pain": ["दर्द", "dard", "dukh", "dukhna", "dukh raha", "dukh rahe", "dard ho raha", "pain", "ache", "aching",
             "दुख रहा", "दुख रहे", "पीड़ा", "peeda"],
    "body ache": ["बदन दर्द", "शरीर दर्द", "हाथ पैर दर्द", "हाथ पैर में दर्द", "badan dard", "sharir dard",
                  "hath pair dard", "hath per dukh", "haath pair me dard", "body ache", "body pain"],
    "breath": ["saans", "sans", "saas", "saans fool", "saans phool", "saans fulna", "saans phoolna",
               "saans lene me dikkat", "breathless", "breathlessness", "short of breath",
               "साँस फूल", "सांस फूल", "दम फूल", "dam fool", "dam phool"],
    "headache": ["sardard", "sar dard", "sir me dard", "sardard ho raha", "head ache"],
    "stomach": ["pet", "pait", "pet dard", "pet me dard", "pet kharab", "stomach", "tummy", "पेट"],
    "throat": ["gala", "gale me dard", "gala kharab", "gale mein kharash", "throat", "sore throat",
               "गला", "गले में दर्द", "गला खराब", "गले में खराश"],
    "weakness": ["kamzori", "kamjori", "weakness", "weak", "thakan", "thakaan", "tiredness", "कमज़ोरी", "थकान"],
}.items():
    EXTRA_FORMS.setdefault(_k, []).extend(f for f in _v if f not in EXTRA_FORMS.get(_k, []))
