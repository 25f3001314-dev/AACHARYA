"""
Builds brain/data/prakriti_questionnaire.json from the doctors' Prakriti Self-Assessment Questionnaire (PDF):
question wording (English), the keyed answer and the points are transcribed from the PDF; Hindi is the spoken form.
Run:  python3 tools/build_prakriti_json.py
"""
import json
import os

SENSITIVE_HI = "यह थोड़ा निजी सवाल है। चाहें तो 'छोड़ो' कह दीजिए।"
BREAKFAST_HI = "क्या आप जल्दी चिढ़ जाते हैं? जैसे नाश्ता समय पर न मिले, या मैच देखते समय बिजली चली जाए।"
FAIR_HI = "क्या आपके परिवार में आपका रंग ज़्यादा गोरा माना जाता है?"
DESIRE_EN = "Do you think you have intense sexual desire?"
DESIRE_HI = "क्या आप मानते हैं कि आपकी कामेच्छा बहुत तीव्र है?"
BREAKFAST_EN = ("Do you get irritated easily? (For example, when you do not get breakfast on time in your hostel or when the "
                "power goes off while watching a cricket match or your favourite movie on television.)")
FAIR_EN = "Among your family members, is your complexion considered fairer?"

# id, dosha, keyed answer, points, English (from the PDF), Hindi (spoken), sensitive
ITEMS = [
    ("K1", "kapha", "yes", 120, "Does your skin remain oily throughout the year in comparison to others?", "क्या दूसरों की तुलना में आपकी त्वचा साल भर तैलीय, यानी चिकनी रहती है?", 0),
    ("K2", "kapha", "yes", 120, "Are your body hair and skin shiny, even when no oil or moisturiser is used?", "क्या बिना तेल या क्रीम लगाए भी आपके शरीर के बाल और त्वचा चमकदार रहते हैं?", 0),
    ("K3A", "kapha", "yes", 40, "Are you considered attractive among your friends?", "क्या आपके दोस्त आपको आकर्षक मानते हैं?", 0),
    ("K3B", "kapha", "yes", 40, "Do even mild or trivial injuries on your body make you upset?", "क्या मामूली चोट लगने पर भी आप परेशान हो जाते हैं?", 0),
    ("K3C", "kapha", "yes", 40, FAIR_EN, FAIR_HI, 0),
    ("K4", "kapha", "yes", 120, DESIRE_EN, DESIRE_HI, 1),
    ("K5A", "kapha", "yes", 60, "Have you got well-built muscles?", "क्या आपकी मांसपेशियाँ अच्छी तरह विकसित हैं?", 0),
    ("K5B", "kapha", "no", 60, "Do you change your body posture frequently? (You cannot manage yourself in a stable posture for a long duration.)",
     "क्या आप बार-बार अपनी मुद्रा बदलते रहते हैं? यानी देर तक एक ही स्थिति में नहीं रह पाते।", 0),
    ("K6", "kapha", "yes", 120, "Have you got a well-nourished and normally developed body? (You are neither malnourished nor obese.)",
     "क्या आपका शरीर सुपोषित और सामान्य रूप से विकसित है? यानी न बहुत दुबले हैं, न मोटे।", 0),
    ("K7A", "kapha", "yes", 40, "Are you lazy and disinterested in activities like morning walk/jogging, swimming or any type of outdoor games?",
     "क्या आपको सुबह की सैर, दौड़, तैराकी या बाहर के खेलों में आलस आता है और रुचि नहीं रहती?", 0),
    ("K7B", "kapha", "yes", 40, "Are you slow in consuming food? (Even after all have left the dining hall, you are still consuming the same amount of food.)",
     "क्या आप खाना बहुत धीरे खाते हैं? यानी सबके उठ जाने के बाद भी आप खाते रहते हैं।", 0),
    ("K7C", "kapha", "yes", 40, "When you go for a morning walk or to college or office, do you walk slowly in comparison to others?",
     "क्या सैर पर या काम पर जाते समय आप दूसरों की तुलना में धीरे चलते हैं?", 0),
    ("K8A", "kapha", "yes", 40, "If you are assigned any work, do you take some extra time to start it?",
     "क्या कोई काम सौंपा जाने पर आप उसे शुरू करने में कुछ ज़्यादा समय लेते हैं?", 0),
    ("K8B", "kapha", "no", 40, BREAKFAST_EN, BREAKFAST_HI, 0),
    ("K8C", "kapha", "yes", 40, "Are you late to develop/suffer from symptoms after exposure to common causative factors? (For example, during seasonal "
     "changes, when your friends easily catch flu, you are still healthy among them.)",
     "क्या मौसम बदलने पर, जब दूसरे आसानी से बीमार पड़ते हैं, तब भी आप देर से बीमार होते हैं या स्वस्थ रहते हैं?", 0),
    ("K9", "kapha", "no", 120, "Does your gait (style of walking) change with respect to speed or manner frequently?",
     "क्या आपके चलने की गति या ढंग बार-बार बदलता रहता है?", 0),
    ("K10A", "kapha", "no", 30, "Do you feel hungry more frequently and consume more food in comparison to others?",
     "क्या आपको दूसरों से ज़्यादा बार भूख लगती है और आप ज़्यादा खाते हैं?", 0),
    ("K10B", "kapha", "yes", 30, "Do you tolerate heat easily?", "क्या आप गर्मी आसानी से सह लेते हैं?", 0),
    ("K10C", "kapha", "no", 30, "Do you consume liquids in greater quantity and frequency in comparison to others?",
     "क्या आप दूसरों से ज़्यादा और बार-बार पानी या दूसरे पेय पीते हैं?", 0),
    ("K10D", "kapha", "yes", 30, "Do you perspire less in comparison to others?", "क्या आपको दूसरों से कम पसीना आता है?", 0),
    ("K11", "kapha", "no", 120, "Are sounds produced frequently in your joints on movement?", "क्या हिलने-डुलने पर आपके जोड़ों से अक्सर आवाज़ आती है?", 0),
    ("K12A", "kapha", "yes", 60, "Have you got a good/attractive complexion?", "क्या आपका रंग-रूप अच्छा और आकर्षक है?", 0),
    ("K12B", "kapha", "yes", 60, "Have you got a sweet and pleasant voice?", "क्या आपकी आवाज़ मीठी और सुखद है?", 0),

    ("P1A", "pitta", "yes", 17, "Are you more comfortable in winter than in summer?", "क्या आप गर्मी की तुलना में सर्दी में ज़्यादा आराम महसूस करते हैं?", 0),
    ("P1B", "pitta", "yes", 17, FAIR_EN, FAIR_HI, 0),
    ("P1C", "pitta", "yes", 17, "Does the temperature of your oral cavity remain towards the upper limit of the normal range?",
     "क्या आपके मुँह के अंदर का तापमान सामान्य से कुछ ऊपर, यानी गर्म रहता है?", 0),
    ("P1D", "pitta", "yes", 17, "Do you have excessive black moles, freckles, etc. on your skin? OR Have you noticed new black moles appearing often on your skin?",
     "क्या आपकी त्वचा पर बहुत काले तिल या झाइयाँ हैं, या नए काले तिल अक्सर निकलते रहते हैं?", 0),
    ("P1E", "pitta", "yes", 17, "Do you feel excessive hunger and thirst in comparison to others?",
     "क्या आपको दूसरों से बहुत ज़्यादा भूख और प्यास लगती है?", 0),
    ("P1F", "pitta", "yes", 17, "Have you experienced premature greying, wrinkling of skin and early baldness?",
     "क्या आपके बाल जल्दी सफ़ेद हुए, त्वचा पर जल्दी झुर्रियाँ आईं या जल्दी गंजापन आया?", 0),
    ("P1G", "pitta", "yes", 17, "Do you have soft, scanty, brown hair on your face, body and head?",
     "क्या आपके चेहरे, शरीर और सिर के बाल मुलायम, कम और भूरे हैं?", 0),
    ("P2A", "pitta", "yes", 24, "Do you often involve yourself in risky and heroic activities requiring physical strength?",
     "क्या आप अक्सर ताकत वाले जोखिम भरे या बहादुरी के काम करते हैं?", 0),
    ("P2B", "pitta", "yes", 24, "Do you have the ability to digest large quantities of food easily?",
     "क्या आप ज़्यादा मात्रा में खाया हुआ खाना आसानी से पचा लेते हैं?", 0),
    ("P2C", "pitta", "yes", 24, "Do you take large quantities of food and drink in comparison to others?",
     "क्या आप दूसरों से ज़्यादा खाना और पीना लेते हैं?", 0),
    ("P2D", "pitta", "yes", 24, "Do you get easily irritated by small/negligible problems in day-to-day life?",
     "क्या रोज़ की छोटी-छोटी बातों पर आप जल्दी चिढ़ जाते हैं?", 0),
    ("P2E", "pitta", "yes", 24, "Do you consume food more frequently than others (5–6 times/day)?",
     "क्या आप दूसरों से ज़्यादा बार खाते हैं? यानी दिन में पाँच-छह बार।", 0),
    ("P3A", "pitta", "yes", 60, "Do you have soft and loose muscle bulk, especially around the joints?",
     "क्या आपकी मांसपेशियाँ, खासकर जोड़ों के आसपास, मुलायम और ढीली हैं?", 0),
    ("P3B", "pitta", "yes", 60, "In comparison to others, do you pass urine and stool in large quantities and perspire more?",
     "क्या दूसरों की तुलना में आपका मल-मूत्र ज़्यादा मात्रा में होता है और पसीना भी ज़्यादा आता है?", 0),
    ("P4", "pitta", "yes", 120, "Do your friends complain of a bad smell being emitted from your body and mouth?",
     "क्या आपके दोस्त कभी आपके शरीर या मुँह से बदबू आने की शिकायत करते हैं?", 0),
    ("P5", "pitta", "no", 120, DESIRE_EN, DESIRE_HI, 1),

    ("V1A", "vata", "yes", 30, "Does your skin remain dry throughout the year in comparison to others?", "क्या दूसरों की तुलना में आपकी त्वचा साल भर रूखी रहती है?", 0),
    ("V1B", "vata", "yes", 30, "Is your body undernourished/emaciated?", "क्या आपका शरीर कमज़ोर या बहुत दुबला है?", 0),
    ("V1C", "vata", "yes", 30, "Have you got a rough, low, broken or obstructed voice?", "क्या आपकी आवाज़ रूखी, धीमी, टूटी हुई या अटकती हुई है?", 0),
    ("V1D", "vata", "yes", 30, "Does your sleep last less than 6 hours per day? OR Can your sleep be disturbed easily?",
     "क्या आप छह घंटे से कम सोते हैं, या आपकी नींद आसानी से टूट जाती है?", 0),
    ("V2A", "vata", "yes", 40, "Do you change your walking speed and style from time to time?", "क्या आप अपने चलने की गति और ढंग समय-समय पर बदलते रहते हैं?", 0),
    ("V2B", "vata", "yes", 40, "Do you keep changing your food habits from time to time?", "क्या आप अपनी खाने की आदतें बार-बार बदलते रहते हैं?", 0),
    ("V2C", "vata", "yes", 40, "Do you keep changing your walking/jogging habit from time to time?", "क्या आप अपनी सैर या दौड़ की आदत बार-बार बदलते रहते हैं?", 0),
    ("V3", "vata", "yes", 120, "Do you keep your joints, eyes, eyebrows, jaw, lips, tongue, head, shoulders, hands and feet frequently moving?",
     "क्या आपके जोड़, आँखें, भौंहें, जबड़ा, होंठ, जीभ, सिर, कंधे, हाथ और पैर अक्सर हिलते रहते हैं?", 0),
    ("V4A", "vata", "yes", 60, "Are you considered talkative among your friends?", "क्या दोस्तों में आपको ज़्यादा बोलने वाला माना जाता है?", 0),
    ("V4B", "vata", "yes", 60, "Do you have prominent veins and tendons all over the body?", "क्या आपके पूरे शरीर में नसें और नाड़ियाँ उभरी हुई दिखती हैं?", 0),
    ("V5A", "vata", "yes", 15, "Do you generally start the work assigned to you immediately?", "क्या आप सौंपा गया काम आम तौर पर तुरंत शुरू कर देते हैं?", 0),
    ("V5B", "vata", "yes", 15, BREAKFAST_EN, BREAKFAST_HI, 0),
    ("V5C", "vata", "yes", 15, "Do you get frightened easily?", "क्या आप जल्दी डर जाते हैं?", 0),
    ("V5D", "vata", "yes", 15, "Do you make friends easily and also lose them easily?", "क्या आप दोस्त जल्दी बना लेते हैं और जल्दी खो भी देते हैं?", 0),
    ("V5E", "vata", "yes", 15, "Do you generally learn things quickly? OR Do you have good grasping power?",
     "क्या आप चीज़ें जल्दी सीख लेते हैं? यानी आपकी ग्रहण-शक्ति अच्छी है।", 0),
    ("V5F", "vata", "yes", 15, "Is your long-term memory weak? (E.g., you can remember only a few names of your friends at your primary school.)",
     "क्या आपकी पुरानी यादें कमज़ोर हैं? जैसे प्राथमिक स्कूल के कुछ ही दोस्तों के नाम याद हैं।", 0),
    ("V5G", "vata", "yes", 15, "Are you more comfortable in summer? OR Do you prefer hot/warm drinks over cold drinks?",
     "क्या आप गर्मी में ज़्यादा आराम महसूस करते हैं, या ठंडे की जगह गर्म पेय पसंद करते हैं?", 0),
    ("V5H", "vata", "yes", 15, "Do you generally develop symptoms immediately after exposure to common causative factors? (You are easily caught by "
     "diseases like flu or allergy during seasonal changes.)", "क्या मौसम बदलते ही आप जल्दी बीमार पड़ जाते हैं, जैसे ज़ुकाम या एलर्जी?", 0),
    ("V6A", "vata", "yes", 60, "Do you shiver in winter more than your friends?", "क्या सर्दी में आप दोस्तों से ज़्यादा काँपते हैं?", 0),
    ("V6B", "vata", "yes", 60, "Do you often feel stiffness in your body after exercise or travelling?", "क्या कसरत या सफ़र के बाद आपके शरीर में अक्सर अकड़न आ जाती है?", 0),
    ("V7", "vata", "yes", 120, "Are your nails, teeth, hands, feet and hairs on your body and face rough?",
     "क्या आपके नाखून, दाँत, हाथ-पैर और शरीर व चेहरे के बाल रूखे-खुरदरे हैं?", 0),
    ("V8A", "vata", "yes", 60, "Do you have cracks on the body, especially on the heels?", "क्या आपके शरीर पर, खासकर एड़ियों में, दरारें पड़ जाती हैं?", 0),
    ("V8B", "vata", "yes", 60, "Are crackling sounds produced in your joints during movements?", "क्या हिलने-डुलने पर आपके जोड़ों से चटकने की आवाज़ आती है?", 0),
]
# maximum scores as printed in the source questionnaire (the Pitta items add to 599; the printed 600 is kept)
MAX = {"kapha": 1440, "pitta": 600, "vata": 960}

if __name__ == "__main__":
    out = {"source": "Prakriti Self-Assessment Questionnaire (team Vaidyas); item text, keyed answers and points transcribed from the PDF",
           "max": MAX, "sensitive_note_hi": SENSITIVE_HI, "items": []}
    sums = {}
    for i, d, key, pts, en, hi, sens in ITEMS:
        out["items"].append({"id": i, "dosha": d, "keyed": key, "points": pts, "en": en, "hi": hi, "sensitive": bool(sens)})
        sums[d] = sums.get(d, 0) + pts
    print("sums:", sums, "printed maxima:", MAX, "items:", len(ITEMS))
    path = os.path.join(os.path.dirname(__file__), "..", "brain", "data", "prakriti_questionnaire.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("written", os.path.abspath(path))
