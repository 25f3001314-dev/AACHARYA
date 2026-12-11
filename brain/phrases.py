"""
Fixed sentences the assistant speaks (Hindi and English). Tamil and Telugu are produced by translating the English
text (see agents/language.py), except for the safety messages in safety.py, which are written in all four languages.

Keep sentences short: they are spoken aloud by a small speaker.
"""

P = {
    # ------------------------------------------------------------------ general
    "greet": {"hi": "नमस्ते! बताइए, मैं आपकी क्या मदद करूँ?", "en": "Namaste! How can I help you?"},
    "greet_first": {
        "hi": "नमस्ते! मैं आचार्य हूँ, आपका आयुर्वेद सहायक। आपको जानकर मैं सलाह आपके हिसाब से दे सकूँगा। आपका नाम क्या है?",
        "en": "Namaste! I am Aacharya, your Ayurveda companion. If I know you a little, I can give advice that suits you. What is your name?"},
    "thanks": {"hi": "आपका स्वागत है। कुछ और पूछना हो तो बताइए।", "en": "You are welcome. Ask me anything else you like."},
    "howareyou": {
        "hi": "मैं ठीक हूँ, धन्यवाद। आप कैसे हैं? दिनचर्या, आहार या योग पर कुछ पूछना हो तो बताइए।",
        "en": "I am doing well, thank you. How are you? Ask me about daily routine, food or yoga whenever you like."},
    "pt_left": {"hi": "{n} सवाल और बाकी हैं।", "en": "{n} questions to go."},
    "flow_paused": {
        "hi": "पहले वाली जाँच रोक दी है; जब कहें, \"जारी रखो\" कहकर वहीं से आगे बढ़ा दूँगा।",
        "en": "I have paused the earlier check; say \"continue\" whenever you want to pick it up again."},
    "sx_resume": {"hi": "ठीक है, वहीं से आगे बढ़ते हैं।", "en": "All right, let us carry on from where we stopped."},
    "kosha_unverified": {
        "hi": "यह सिद्धांत-कोश (Siddhanta Kosha, CC BY 4.0) से है; श्लोक और संदर्भ वहीं से लिए गए हैं और मैंने उन्हें मूल ग्रंथ से मिलाकर नहीं देखा है।",
        "en": "This is from the Siddhanta Kosha dataset (CC BY 4.0); the verse and its reference come from there and I have not checked them against the printed text."},
    "kosha_prefix": {
        "hi": "मेरे अपने स्रोतों में इसका उत्तर नहीं है, पर शास्त्रीय सिद्धांतों के संग्रह में यह मिलता है:",
        "en": "My own sources do not cover this, but the collection of classical principles has it:"},
    "both_sources": {
        "hi": "शास्त्रीय सिद्धांत की दृष्टि से:",
        "en": "In terms of the classical principle:"},
    "low_mood_note": {
        "hi": "आपने जो बताया वह हल्की बात नहीं है, और उसे कहना भी आसान नहीं होता। मन लगातार भारी या उदास रहे तो "
              "टेली-मानस 14416 पर नि:शुल्क बात की जा सकती है, और किसी भरोसेमंद व्यक्ति से कहना भी उतना ही काम आता है। "
              "नींद के बारे में जो मैं बता सकता हूँ, वह साथ-साथ देख लेते हैं।",
        "en": "What you have said is not a small thing, and saying it is not easy either. If the heaviness stays, "
              "Tele-MANAS is free to call on 14416, and telling someone you trust helps just as much. Let us look "
              "at the sleep side alongside that."},
    "roga_source": {
        "hi": "यह {refs} के आधार पर है।",
        "en": "This rests on {refs}."},
    "roga_unverified": {
        "hi": "शब्द मेरे हैं; श्लोकों का अंग्रेज़ी अनुवाद एक सार्वजनिक डेटासेट से लिया गया है और मैंने उसे छपे ग्रंथ से मिलाकर नहीं देखा है। "
              "किसी भी मात्रा या योग के लिए वैद्य से पूछिए।",
        "en": "The words are mine; the English translation of the verses comes from a public dataset and I have not "
              "checked it against the printed text. For any quantity or formulation, ask a vaidya."},
    "roga_more": {
        "hi": "पथ्य-अपथ्य, पूर्वरूप या चिकित्सा सूत्र में से जो जानना हो, पूछ लीजिए।",
        "en": "Ask me for the diet, the early signs or the line of treatment, whichever you want next."},
    "roga_why": {
        "hi": "यह सलाह क्यों दी जाती है:",
        "en": "Why this advice is given:"},
    "roga_verse_prefix": {
        "hi": "{name} के {label} पर चरक का मूल अंश, अंग्रेज़ी अनुवाद में:",
        "en": "Charaka's own passage on {label} in {name}, in English translation:"},
    "roga_verse_note": {
        "hi": "यह अनुवाद एक सार्वजनिक डेटासेट से है, मेरा नहीं, और छपे ग्रंथ से मिलाया नहीं गया है।",
        "en": "That translation is from a public dataset, not mine, and has not been checked against print."},
    "no_verse": {
        "hi": "मेरे पास ग्रंथों का पूरा मूल पाठ नहीं है, इसलिए मैं किसी पेज या श्लोक संख्या का पाठ नहीं सुना सकता; अंदाज़े से श्लोक गढ़ना गलत होगा। "
              "मेरे पास अध्याय-स्तर के सारांश हैं और उन्हीं के आधार पर मैं विषय समझा सकता हूँ। किस विषय पर जानना है?",
        "en": "I do not have the full text of the classical works, so I cannot read out a page or a numbered verse, and making "
              "one up would be worse. What I have are chapter-level summaries, and I can explain a topic from those. Which "
              "topic would you like?"},
    "no_research": {
        "hi": "मेरे पास शोध-पत्रों (research papers) का डेटाबेस नहीं है, इसलिए मैं किसी अध्ययन, लेखक या DOI का हवाला नहीं दे सकता; "
              "अंदाज़े से नाम या नंबर बताना गलत होगा। मैं आयुर्वेद के शास्त्रीय ग्रंथों के सारांश से जवाब दे सकता हूँ और हर जवाब के साथ स्रोत बताता हूँ। "
              "वैज्ञानिक अध्ययन के लिए PubMed या AYUSH Research Portal देखिए।",
        "en": "I do not have a database of research papers, so I cannot give you a study, its authors or a DOI; inventing one "
              "would be worse than saying so. I can answer from summaries of the classical Ayurvedic texts and name the source "
              "each time. For clinical studies, look at PubMed or the AYUSH Research Portal."},
    "hearing": {"hi": "जी, मैं आपकी बात समझ पा रहा हूँ। बताइए, क्या पूछना है?", "en": "Yes, I can follow you. What would you like to ask?"},
    "ok_care": {"hi": "ठीक है। अपना ध्यान रखिए।", "en": "All right. Take care of yourself."},
    "bye": {"hi": "ठीक है, ध्यान रखिए। फिर मिलते हैं।", "en": "Take care. See you again."},
    "help": {
        "hi": "मैं आयुर्वेद, दिनचर्या, ऋतुचर्या, आहार और योग पर बता सकता हूँ। आप अपनी तकलीफ़ बताएँ तो मैं कुछ सवाल पूछकर संभावित कारण और घरेलू उपाय बताऊँगा। प्रकृति परीक्षण भी कर सकता हूँ। मैं डॉक्टर का विकल्प नहीं हूँ।",
        "en": "I can help with Ayurveda, daily routine, seasonal routine, food and yoga. If you tell me a problem, I will ask a few questions and suggest possible causes and home remedies. I can also test your prakriti. I am not a substitute for a doctor."},
    "identity": {
        "hi": "मैं आचार्य हूँ, आयुर्वेद पर आधारित एक सहायक। मैं आयुर्वेद के स्रोतों से जवाब देता हूँ, पर डॉक्टर का विकल्प नहीं हूँ।",
        "en": "I am Aacharya, an assistant built on Ayurveda. I answer from Ayurvedic sources, but I am not a substitute for a doctor."},
    # A reviewer asked about Vatsanabha and Hinguleshwar and was told they were outside the assistant's subject.
    # They are not: one is aconite, the other a mercury preparation. Turning the question away taught the person
    # nothing, where saying plainly what they are is the only useful answer a machine can give about them.
    "dravya_visha": {
        "hi": "यह द्रव्य विष या उपविष की श्रेणी में आता है। शास्त्र इसे शोधन के बाद, वैद्य की देखरेख में ही प्रयोग करने को कहते हैं; "
              "अशोधित या अपनी समझ से लिया गया यह प्राणघातक हो सकता है। इसकी मात्रा, रूप या प्रयोग मैं नहीं बताऊँगा। किसी "
              "आयुर्वेद वैद्य से मिलिए। यदि किसी ने इसे खा लिया है तो तुरंत 112 पर कॉल कीजिए।",
        "en": "This drug belongs to the visha or upavisha group — the poisons. The texts allow it only after classical "
              "purification and only under a vaidya's care; taken unpurified or on one's own judgement it can kill. I "
              "will not give its quantity, form or use. Please see an Ayurveda vaidya. If someone has swallowed it, "
              "call 112 at once."},
    "dravya_rasa": {
        "hi": "यह रस-औषधि है, यानी धातु-खनिज से बनी दवा। इसे शोधन और मारण की शास्त्रीय विधि के बाद, वैद्य के निर्देश पर ही लिया "
              "जाता है; बाज़ार से लेकर खुद प्रयोग करने पर भारी धातु का विष शरीर में जमा हो सकता है। इसकी मात्रा या प्रयोग मैं नहीं "
              "बताऊँगा। किसी आयुर्वेद वैद्य से परामर्श कीजिए।",
        "en": "This is a rasa aushadhi — a medicine made from a metal or mineral. It is taken only after the classical "
              "shodhana and marana steps and only on a vaidya's instruction; bought over a counter and used on one's "
              "own, it can leave heavy metal in the body. I will not give its quantity or use. Please consult an "
              "Ayurveda vaidya."},
    "dravya_unknown": {
        "hi": "यह द्रव्य आयुर्वेद का ही विषय है, पर मेरे संग्रह में इस पर कोई अंश नहीं है, और अंदाज़े से गुण या प्रयोग बताना गलत होगा। "
              "किसी वैद्य से या द्रव्यगुण की पुस्तक से देखिए। मैं आहार, दिनचर्या, ऋतुचर्या, योग और सामान्य सिद्धांतों पर मदद कर सकता हूँ।",
        "en": "This drug is part of Ayurveda, but my collection holds no passage on it, and guessing its properties or "
              "use would be wrong. Please check with a vaidya or a Dravyaguna text. I can help with food, daily and "
              "seasonal routine, yoga and the general principles."},
    "out_of_scope": {
        "hi": "यह मेरे दायरे से बाहर है। मैं आयुर्वेद, दिनचर्या, ऋतुचर्या, आहार और योग पर मदद कर सकता हूँ।",
        "en": "That is outside what I can help with. I can help with Ayurveda, daily routine, seasonal routine, food and yoga."},
    "how_help": {"hi": "ठीक है। बताइए, मैं आपकी कैसे मदद कर सकता हूँ?", "en": "All right. How can I help you?"},
    "weather_now": {
        "hi": "मेरे पास आज के मौसम की जानकारी नहीं है। कैलेंडर के हिसाब से अभी {ritu} ऋतु है। चाहें तो पूछिए कि इस ऋतु में क्या खाना चाहिए।",
        "en": "I do not have today's weather. By the calendar it is the {ritu} season now. You can ask me what to eat in this season."},
    "no_speech": {"hi": "मुझे कुछ सुनाई नहीं दिया। कृपया दोबारा बोलिए।", "en": "I did not hear anything. Please say it again."},
    "error": {"hi": "माफ़ कीजिए, अभी कुछ गड़बड़ हो गई। कृपया दोबारा पूछिए।", "en": "Sorry, something went wrong. Please ask again."},
    "still_there": {"hi": "क्या आप वहाँ हैं? मैं दोबारा पूछता हूँ।", "en": "Are you there? Let me ask again."},
    "wait_ok": {"hi": "ठीक है, जब आप तैयार हों तब मुझे फिर बुला लीजिए।", "en": "All right. Call me again whenever you are ready."},
    "unclear_yesno": {"hi": "कृपया हाँ या नहीं में बताइए।", "en": "Please answer yes or no."},
    "no_model": {"hi": "अभी मेरा मॉडल उपलब्ध नहीं है, इसलिए स्रोत से सीधा उत्तर दे रहा हूँ।", "en": "My language model is not available right now, so I am answering straight from the source."},
    # Both of these are read aloud. The old wording spent a dozen words apologising before the answer began, which
    # on a speaker buries the answer and, in front of a warning, makes the warning sound optional. The honest signal
    # survives in three words; the citations under the reply carry the rest.
    "weak_prefix": {"hi": "इससे जुड़ी बात यह है:", "en": "Related, from my sources:"},
    "general_prefix": {"hi": "सामान्य जानकारी के तौर पर:", "en": "In general:"},
    "dont_know": {
        "hi": "मुझे इसका पक्का जवाब नहीं पता। कृपया अपने वैद्य या डॉक्टर से पूछें।",
        "en": "I do not know this for sure. Please ask your Vaidya or doctor."},
    "diet_veg_filtered": {
        "hi": "आपके आहार के हिसाब से मैं इसका उत्तर नहीं दे रहा हूँ। कृपया किसी आयुर्वेद वैद्य से पूछें।",
        "en": "I am not giving this answer because it does not match your diet. Please ask an Ayurvedic doctor."},
    # The team's own safety rules: a child under twelve gets no medicine, no kadha and no home remedy from us —
    # the parents are spoken to, only general food and routine are discussed, and the danger signs send them to a
    # doctor. A caution line under a honey remedy was not enough; the remedy itself has to go.
    # Pregnancy: the team's rules say no herb advice at all, and the caution goes into every answer. Triphala was
    # being described to a pregnant person as though she had asked an ordinary question about a fruit.
    "pregnancy_no_herb": {
        "hi": "गर्भावस्था में मैं कोई जड़ी-बूटी या योग लेने-न लेने की सलाह नहीं दूँगा — कई द्रव्य इस समय वर्जित हैं, और यह "
              "निर्णय आपको देख रहे वैद्य या डॉक्टर का है। उनसे इसी नाम से पूछ लीजिए। भोजन, दिनचर्या, नींद और हल्की चर्या पर "
              "मैं ज़रूर मदद कर सकता हूँ। रक्तस्राव, तेज़ पेट दर्द, पानी जैसा स्राव या बच्चे की हलचल में कमी हो तो तुरंत डॉक्टर के पास जाइए।",
        "en": "In pregnancy I will not advise for or against any herb or preparation — several are forbidden at this "
              "time, and that decision belongs to the vaidya or doctor who is seeing you. Please ask them by name. I can "
              "certainly help with food, daily routine, sleep and gentle activity. Bleeding, severe belly pain, watery "
              "discharge, or the baby moving less — go to a doctor at once."},
    "child_no_remedy": {
        "hi": "बच्चों के लिए मैं घरेलू नुस्खा, काढ़ा या दवा नहीं बताता — छोटे शरीर में मात्रा और असर दोनों अलग होते हैं। "
              "सामान्य बातें ये हैं: हल्का, ताज़ा और गरम भोजन, पूरा आराम, और थोड़ा-थोड़ा पानी या तरल बार-बार। "
              "बुखार, दस्त, तेज़ साँस, बहुत सुस्ती, या दूध-पानी छोड़ देना — इनमें से कुछ भी हो तो बाल-रोग विशेषज्ञ को दिखाइए। "
              "एक साल से छोटे बच्चे को शहद बिलकुल न दें।",
        "en": "For a child I do not give a home remedy, a kadha or a medicine — in a small body both the amount and the "
              "effect are different. The general measures are these: light, fresh, warm food, full rest, and small sips "
              "of water or fluid often. Fever, loose motions, fast breathing, great lethargy, or refusing milk and water "
              "— with any of these, please see a paediatrician. Never give honey to a child under one year."},
    "child_caution": {
        "hi": "बच्चों में कोई भी घरेलू उपाय करने से पहले बाल-रोग विशेषज्ञ से पूछ लें।",
        "en": "For children, please check with a paediatrician before trying any home remedy."},
    "source_label": {"hi": "स्रोत:", "en": "Source:"},
    "related_source_label": {"hi": "संबंधित स्रोत:", "en": "Related source:"},
    "prakriti_tip": {"hi": "आपकी प्रकृति ({label}) के लिए:", "en": "For your prakriti ({label}):"},
    "season_tip": {"hi": "इस ऋतु ({ritu}) में:", "en": "In this season ({ritu}):"},

    # ------------------------------------------------------------------ onboarding
    "onb_name_retry": {"hi": "माफ़ कीजिए, नाम समझ नहीं आया। कृपया सिर्फ़ अपना नाम बताइए।", "en": "Sorry, I did not catch the name. Please say only your name."},
    "onb_ask_name": {"hi": "आपका नाम क्या है?", "en": "What is your name?"},
    "onb_ask_age": {"hi": "आपकी उम्र कितनी है?", "en": "How old are you?"},
    "onb_age_retry": {"hi": "उम्र समझ नहीं आई। कृपया संख्या में बताइए, जैसे पच्चीस।", "en": "I did not get the age. Please say a number, for example twenty-five."},
    "onb_ask_sex": {"hi": "आप पुरुष हैं, महिला हैं, या अन्य?", "en": "Are you male, female, or other?"},
    "onb_sex_retry": {"hi": "कृपया बताइए: पुरुष, महिला या अन्य?", "en": "Please say: male, female, or other?"},
    "intake_intro": {
        "hi": "ज़रूर, आपके सवाल का जवाब मैं दूँगा। पर उससे पहले थोड़ा परिचय और प्रकृति परीक्षण कर लेते हैं, ताकि सलाह आपके हिसाब से हो।",
        "en": "Certainly, I will answer your question. But first a short introduction and a prakriti check, so that my advice fits you."},
    "intake_ptest": {
        "hi": "धन्यवाद! अब आपकी प्रकृति, यानी वात, पित्त, कफ का स्वभाव, जाँचते हैं।",
        "en": "Thank you! Now let us find your prakriti, that is your vata, pitta and kapha nature."},
    "intake_now_answer": {"hi": "अब आपके सवाल पर आते हैं।", "en": "Now, to your question."},
    "onb_ask_diet": {"hi": "आप शाकाहारी हैं या मांसाहारी?", "en": "Are you vegetarian or non-vegetarian?"},
    "onb_diet_retry": {"hi": "कृपया बताइए: शाकाहारी या मांसाहारी?", "en": "Please say: vegetarian or non-vegetarian?"},
    "onb_ask_place": {"hi": "आप किस शहर या राज्य में रहते हैं?", "en": "Which city or state do you live in?"},
    "onb_ask_ptest": {
        "hi": "धन्यवाद! अब क्या आप अपनी प्रकृति, यानी वात, पित्त, कफ का स्वभाव, जाँचना चाहेंगे? इसमें लगभग {n} छोटे सवाल हैं, हाँ या नहीं में जवाब देने हैं। बीच में रुक सकते हैं।",
        "en": "Thank you! Would you like to find your prakriti, that is your vata, pitta and kapha nature? It has about {n} short questions to answer yes or no. You can stop in between."},
    "onb_done": {
        "hi": "ठीक है। आप कभी भी 'प्रकृति परीक्षण' कहकर इसे शुरू कर सकते हैं। अब बताइए, मैं कैसे मदद करूँ?",
        "en": "All right. You can start it any time by saying 'prakriti test'. Now, how can I help you?"},
    "onb_offer": {
        "hi": "अगर आप अपना नाम, उम्र और खान-पान बता दें तो मैं सलाह आपके हिसाब से दे सकूँगा। क्या अभी बता सकते हैं?",
        "en": "If you tell me your name, age and diet, I can make my advice fit you. Can you tell me now?"},
    "onb_declined": {"hi": "ठीक है। जब चाहें 'सेटअप' कहकर शुरू कर सकते हैं।", "en": "All right. You can say 'setup' whenever you wish to start."},
    "onb_welcome_back": {"hi": "आपकी जानकारी मेरे पास है।", "en": "I already have your details."},

    # ------------------------------------------------------------------ prakriti test
    "pt_start": {
        "hi": "ठीक है, शुरू करते हैं। अपनी आम, लंबे समय की आदतों के हिसाब से जवाब दीजिए, आज की किसी अस्थायी हालत के हिसाब से नहीं। 'हाँ', 'नहीं' या 'छोड़ो' कहिए।",
        "en": "Let us begin. Answer by your usual, long-standing nature, not by a temporary condition today. Say yes, no, or skip."},
    "pt_q": {"hi": "सवाल {i}/{n}: {q}", "en": "Question {i}/{n}: {q}"},
    "pt_private": {"hi": "यह एक निजी सवाल है, आप चाहें तो 'पता नहीं' कह सकते हैं।", "en": "This is a personal question; you may say skip."},
    "pt_half": {"hi": "आधा रास्ता पूरा हो गया।", "en": "Halfway there."},
    "pt_almost": {"hi": "बस कुछ ही सवाल बाकी हैं।", "en": "Only a few questions are left."},
    "pt_unclear": {"hi": "कृपया हाँ या नहीं में बताइए। सवाल छोड़ना हो तो 'पता नहीं' कहिए, रोकना हो तो 'रुको' कहिए।", "en": "Please answer yes or no. Say skip to pass this question, or stop to end the test."},
    "pt_paused": {
        "hi": "ठीक है, परीक्षण यहीं रोक देता हूँ। जब चाहें 'प्रकृति परीक्षण जारी रखो' कहिए।",
        "en": "All right, I will pause the test here. Say 'continue the prakriti test' whenever you like."},
    "pt_resume": {"hi": "ठीक है, जहाँ छोड़ा था वहीं से शुरू करते हैं।", "en": "All right, let us continue from where we stopped."},
    "pt_resume_offer": {"hi": "आपका प्रकृति परीक्षण अधूरा है। जारी रखें?", "en": "Your prakriti test is unfinished. Shall we continue?"},
    "pt_incomplete": {
        "hi": "आपने कई सवाल छोड़ दिए, इसलिए नतीजा पक्का नहीं बन सका। चाहें तो परीक्षण फिर से कर सकते हैं।",
        "en": "You skipped many questions, so I could not form a reliable result. You can take the test again."},
    "pt_inconclusive": {
        "hi": "आपके जवाबों से कोई साफ़ प्रधान दोष नहीं दिखा। चाहें तो परीक्षण फिर से कर सकते हैं।",
        "en": "Your answers did not show a clear predominant dosha. You can take the test again."},
    "pt_result_head": {"hi": "आपकी प्रकृति {label} है।", "en": "Your prakriti is {label}."},
    "pt_scores": {"hi": "अंक प्रतिशत में: वात {v}, पित्त {p}, कफ {k}।", "en": "Scores in percent: vata {v}, pitta {p}, kapha {k}."},
    "pt_do": {"hi": "आपके लिए सुझाव:", "en": "Suggestions for you:"},
    "pt_avoid": {"hi": "ध्यान रखें:", "en": "Take care to:"},
    "pt_note": {
        "hi": "यह स्वयं-मूल्यांकन प्रश्नावली का संकेत है, कोई चिकित्सकीय निदान नहीं।",
        "en": "This is an indication from a self-assessment questionnaire, not a medical diagnosis."},
    "pt_have": {"hi": "आपकी प्रकृति {label} दर्ज है।", "en": "Your prakriti on record is {label}."},
    "pt_none": {"hi": "अभी आपकी प्रकृति दर्ज नहीं है। क्या आप प्रकृति परीक्षण करना चाहेंगे?", "en": "Your prakriti is not on record yet. Would you like to take the prakriti test?"},
    "pt_again": {"hi": "आपका परीक्षण पहले हो चुका है। फिर से करना चाहेंगे?", "en": "You have taken the test before. Would you like to take it again?"},

    # ------------------------------------------------------------------ symptom flow
    "sx_start": {
        "hi": "आपने {name} बताया। मैं कुछ सवाल पूछता हूँ, कृपया हाँ या नहीं में जवाब दीजिए।",
        "en": "You mentioned {name}. I will ask a few questions; please answer yes or no."},
    "sx_rf_head": {"hi": "पहले कुछ ज़रूरी सवाल।", "en": "First, a few important questions."},
    "sx_rf_tail": {"hi": "इनमें से किसी का भी जवाब हाँ हो तो 'हाँ' कहिए, वरना 'नहीं'।", "en": "If the answer to any of these is yes, say yes; otherwise say no."},
    "sx_rf_each": {"hi": "ठीक है, मैं एक-एक करके पूछता हूँ।", "en": "All right, I will ask them one by one."},
    "sx_rf_soon": {
        "hi": "यह लक्षण गंभीर हो सकता है, इसलिए घरेलू उपाय के बजाय कृपया जल्द से जल्द डॉक्टर को दिखाइए।",
        "en": "This symptom can be serious, so please see a doctor as soon as possible instead of using home remedies."},
    "sx_restricted_preg": {
        "hi": "गर्भावस्था में घरेलू उपाय बिना डॉक्टर की सलाह के न करें। कृपया अपने डॉक्टर से मिलें।",
        "en": "During pregnancy, please do not use home remedies without a doctor's advice. Please see your doctor."},
    "sx_restricted_child": {
        "hi": "बच्चों की तकलीफ़ में घरेलू उपाय से पहले डॉक्टर या बाल-रोग विशेषज्ञ को दिखाना बेहतर है।",
        "en": "For a child's illness, it is better to see a doctor or paediatrician before any home remedy."},
    "sx_ask_duration": {"hi": "यह तकलीफ़ कितने दिन से है?", "en": "For how many days have you had this?"},
    "sx_duration_retry": {"hi": "कृपया दिनों में बताइए, जैसे दो दिन या एक हफ़्ता।", "en": "Please tell me in days, for example two days or one week."},
    "sx_found": {"hi": "आपके जवाबों से अंदाज़ा है कि संभावित कारण है: {cause}।", "en": "From your answers, a possible cause is: {cause}."},
    "sx_now": {"hi": "अभी के लिए:", "en": "For now:"},
    "sx_remedies": {"hi": "घरेलू उपाय:", "en": "Home remedies:"},
    "sx_avoid": {"hi": "परहेज़:", "en": "Avoid:"},
    "sx_long": {
        "hi": "यह तकलीफ़ {d} दिन से है, जो काफ़ी लंबा समय है, इसलिए डॉक्टर से मिलना ज़रूरी है।",
        "en": "You have had this for {d} days, which is a long time, so seeing a doctor is important."},
    "sx_dosha_note": {
        "hi": "आपकी प्रकृति में {dosha} प्रधान है, इसलिए इस पर और ध्यान दीजिए।",
        "en": "{dosha} is prominent in your prakriti, so please pay extra attention to this."},
    "sx_also": {"hi": "इसके अलावा {cause} की संभावना भी है।", "en": "It could also be {cause}."},
    "sx_needs_test": {"hi": "इसकी पुष्टि के लिए जाँच करवाना ज़रूरी है।", "en": "A medical test is needed to confirm this."},
    "sx_no_clear": {
        "hi": "आपके जवाबों से मुझे कोई साफ़ कारण नहीं दिखता। फिलहाल आराम करें, गुनगुना पानी पिएँ और हल्का भोजन लें।",
        "en": "I cannot see a clear cause from your answers. For now, rest, sip warm water and eat light food."},
    "sx_offer_yoga": {"hi": "क्या आप इसके लिए योग या प्राणायाम जानना चाहेंगे?", "en": "Would you like to know a yoga or pranayama practice for this?"},
    "sx_offer_more": {"hi": "क्या आप कुछ और पूछना चाहेंगे?", "en": "Would you like to ask something else?"},
    "sx_paused": {"hi": "ठीक है, यहीं रोक देता हूँ। जब चाहें अपनी तकलीफ़ फिर बताइए।", "en": "All right, I will stop here. Tell me about your problem again whenever you like."},
    "sx_cancel": {"hi": "ठीक है, यहीं रोकते हैं।", "en": "All right, let us stop here."},

    # ------------------------------------------------------------------ yoga
    "yg_none": {"hi": "आप किस तकलीफ़ या उद्देश्य के लिए योग जानना चाहते हैं? जैसे नींद, तनाव, कमर दर्द।", "en": "For which problem or purpose would you like a yoga practice? For example sleep, stress or back pain."},
    "yg_intro": {"hi": "आपके लिए एक अभ्यास:", "en": "A practice for you:"},
    "yg_time": {"hi": "समय:", "en": "Time:"},
    "yg_benefit": {"hi": "लाभ:", "en": "Benefit:"},
    "yg_care": {"hi": "ध्यान रखें:", "en": "Please note:"},
    "yg_next": {"hi": "एक और अभ्यास बताऊँ?", "en": "Shall I tell you another one?"},
    "yg_done": {"hi": "ठीक है। रोज़ थोड़ा अभ्यास करें, और तकलीफ़ हो तो रुक जाएँ।", "en": "All right. Practise a little every day, and stop if it hurts."},
    "yg_caution": {
        "hi": "चोट, दर्द, गर्भावस्था या किसी बीमारी में योग शुरू करने से पहले डॉक्टर से पूछ लें।",
        "en": "If you have an injury, pain, pregnancy or any illness, ask your doctor before starting yoga."},

    # ------------------------------------------------------------------ profile
    "name_is": {"hi": "आपका नाम {name} दर्ज है।", "en": "Your name on record is {name}."},
    "name_unknown": {"hi": "अभी आपका नाम दर्ज नहीं है। आपका नाम क्या है?", "en": "I do not have your name yet. What is your name?"},
    "delete_confirm": {"hi": "क्या आप सच में अपनी सारी जानकारी मिटाना चाहते हैं? हाँ या नहीं बताइए।", "en": "Do you really want to erase all your information? Please say yes or no."},
    "deleted": {"hi": "आपकी सारी जानकारी मिटा दी गई है।", "en": "All your information has been erased."},
    "delete_cancel": {"hi": "ठीक है, कुछ नहीं मिटाया।", "en": "All right, nothing was erased."},
    "profile_saved": {"hi": "ठीक है, दर्ज कर लिया।", "en": "Noted."},
}

_DEFAULT = "hi"


def ph(key: str, lang: str = "hi", **kw) -> str:
    """The sentence for `key` in Hindi or English (Tamil and Telugu use the English text, which is translated later)."""
    entry = P[key]
    text = entry["hi"] if lang == "hi" else entry["en"]
    return text.format(**kw) if kw else text
