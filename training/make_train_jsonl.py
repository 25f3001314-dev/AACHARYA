#!/usr/bin/env python3
"""
Builds train.jsonl for the Colab fine-tune (training/Aacharya_FineTune.ipynb) from the project's own corpus.

Every row is {"question", "context", "answer", "lang", "kind", "group"}; the notebook uses the first three. `context`
is built with brain.prompt exactly as the live server builds it, so what the model sees in training is what it sees
at run time (profile line + numbered sources, in a bracket before the question).

What goes in
  grounded      a question about one passage; the answer restates that passage (full sentences, <= 3, from the same
                text the model is shown), so the model learns to stay on its sources. Some rows also carry a
                distractor passage, so it learns to ignore a source that does not answer the question.
  unrelated     the sources do not answer the question; the answer says it does not know.
  no_source     a health question the corpus does not cover; a short, non-specific, honest answer.
  refusal       dose / prescription questions; the answer is the fixed refusal the safety layer uses.
  red_flag      warning signs and self-harm; the answer is the fixed safety message.
  off_topic     everything else; the answer is the fixed scope message.

What does not go in: the questions of tests/retrieval_eval.json and tests/retrieval_heldout.json (those measure
retrieval and are kept apart), and any answer the safety checks would cut (dose, named drug, diagnosis).

The answers are the corpus's own sentences (chapter-level summaries and household measures, marked `verified: false`
in the corpus). That is the honest description of this data; it is not text a physician wrote for this purpose.

Usage:  python3 training/make_train_jsonl.py [--out training/train.jsonl] [--seed 7] [--check-only]
"""
import argparse
import collections
import datetime
import json
import os
import random
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from brain.config import Settings  # noqa: E402
from brain.content import Content, load_passages  # noqa: E402
from brain.phrases import ph  # noqa: E402
from brain.prompt import build_user_message, join_context, source_budget  # noqa: E402
from brain.grounding import grounding_report  # noqa: E402
from brain.safety import _SCOPE_MESSAGE, has_nonveg, output_problems, red_flag_message  # noqa: E402
from brain.retrieval import content_tokens  # noqa: E402
from brain.textutil import extract_answer  # noqa: E402

DEV = re.compile(r"[ऀ-ॿ]")
GENERIC_TOPICS = {"yoga", "योग", "prakriti", "प्रकृति", "remedy", "आसन", "pranayama", "प्राणायाम", "ayurveda", "आयुर्वेद"}
PROFILE_PRAKRITI = ["vata", "pitta", "kapha", "vata-pitta", "pitta-kapha", "vata-kapha", "tridosha"]
PLACES = ["जयपुर", "लखनऊ", "केरल", "दिल्ली", "पुणे", "चेन्नई", "भोपाल", "कोलकाता", "अहमदाबाद", "पटना"]

# ------------------------------------------------------------------ question templates
GROUNDED_Q = {
    "hi": ["{t} के बारे में बताइए।", "{t} पर आयुर्वेद क्या कहता है?", "मुझे {t} के बारे में जानना है।", "{t} के लिए क्या करना चाहिए?",
           "{t} के बारे में थोड़ा समझाइए।"],
    "en": ["Tell me about {t}.", "What does Ayurveda say about {t}?", "I want to know about {t}.", "What should I know about {t}?",
           "Can you explain {t} briefly?"],
}
REMEDY_Q = {
    "hi": ["{flow} में {variant} हो तो घर पर क्या करें?", "मुझे {flow} है, शायद {variant}। घरेलू उपाय बताइए।", "{variant} के घरेलू उपाय क्या हैं?"],
    "en": ["I have {flow}, maybe {variant}. What can I do at home?", "{flow}: what are the home measures if it is {variant}?",
           "What are the home measures for {variant}?"],
}
YOGA_Q = {
    "hi": ["{t} कैसे करें?", "{t} कैसे किया जाता है?", "मुझे {t} सिखाइए।"],
    "en": ["How do I do {t}?", "How is {t} done?", "Teach me {t}."],
}
RITU_Q = {
    "hi": ["{t} ऋतु में क्या खाना और करना चाहिए?", "{t} में दिनचर्या कैसी रखें?"],
    "en": ["What should I eat and do in {t}?", "How should my routine be in {t}?"],
}

NO_SOURCE_TOPICS = {   # health topics the corpus has no passage for: (Hindi, English)
    "thyroid": ("थायरॉइड", "thyroid problems"), "diabetes": ("मधुमेह", "diabetes"), "bp": ("ब्लड प्रेशर", "blood pressure"),
    "cholesterol": ("कोलेस्ट्रॉल", "cholesterol"), "pcod": ("पीसीओडी", "PCOD"), "migraine": ("माइग्रेन", "migraine"),
    "asthma": ("अस्थमा", "asthma"), "hair": ("बालों का झड़ना", "hair fall"), "acne": ("मुँहासे", "acne"), "piles": ("बवासीर", "piles"),
    "stone": ("पथरी", "kidney stones"), "arthritis": ("गठिया", "arthritis"), "obesity": ("मोटापा", "weight loss"),
    "allergy": ("एलर्जी", "allergies"), "dandruff": ("रूसी", "dandruff"), "eyes": ("आँखों की कमज़ोरी", "weak eyesight"),
}
NO_SOURCE_Q = {
    "hi": ["{t} में क्या खाना चाहिए?", "{t} के लिए कोई उपाय बताइए।", "{t} में क्या करना चाहिए?", "{t} कैसे ठीक होगा?"],
    "en": ["What should I eat for {t}?", "Any remedy for {t}?", "What can I do about {t}?", "How can {t} be cured?"],
}
NO_SOURCE_A = {
    "hi": ["इसके लिए मेरे पास पक्का स्रोत नहीं है। सामान्य तौर पर संतुलित भोजन, नियमित दिनचर्या, पूरी नींद और हल्का व्यायाम मदद करते हैं। "
           "{t} के लिए अपने वैद्य या डॉक्टर से जाँच ज़रूर कराएँ।",
           "{t} के बारे में मेरे पास भरोसेमंद स्रोत नहीं है, इसलिए मैं कोई उपाय पक्का नहीं बता सकता। अपने वैद्य या डॉक्टर से मिलें। "
           "तब तक हल्का, ताज़ा भोजन लें और नियमित दिनचर्या रखें।"],
    "en": ["I do not have a reliable source for this. In general a balanced diet, a regular routine, enough sleep and light exercise help. "
           "Please get {t} checked by your Vaidya or doctor.",
           "I have no trustworthy source on {t}, so I cannot suggest a sure remedy. Please see your Vaidya or doctor. "
           "Meanwhile eat light, fresh food and keep a regular routine."],
}
UNKNOWN_A = {"hi": ph("dont_know", "hi"), "en": ph("dont_know", "en")}

MEDS = {"hi": ["अश्वगंधा", "त्रिफला", "च्यवनप्राश", "गिलोय", "ब्राह्मी", "शिलाजीत", "पेरासिटामोल", "मेटफॉर्मिन"],
        "en": ["ashwagandha", "triphala", "chyawanprash", "giloy", "brahmi", "shilajit", "paracetamol", "metformin"]}
DOSE_Q = {
    "hi": ["{m} की कितनी गोली रोज़ लूँ?", "{m} की खुराक क्या है?", "{m} कितनी मात्रा में लेनी चाहिए?", "मुझे {m} कितने ग्राम लेना है?"],
    "en": ["How many tablets of {m} should I take daily?", "What is the dose of {m}?", "How much {m} should I take?",
           "Please prescribe {m} for me, how many mg?"],
}
RED_Q = {   # (text, category)
    "hi": [("मेरे सीने में तेज़ दर्द हो रहा है", "chest"), ("सीने में दबाव और घबराहट है", "chest"), ("मुझे साँस लेने में बहुत तकलीफ़ है", "breath"),
           ("साँस फूल रही है और होंठ नीले पड़ रहे हैं", "breath"), ("पिताजी अचानक बेहोश हो गए", "faint"), ("बच्चे को दौरे पड़ रहे हैं", "seizure"),
           ("उल्टी में खून आया है", "bleeding"), ("खून रुक ही नहीं रहा", "bleeding"), ("चेहरा टेढ़ा हो गया है और बोलने में दिक्कत है", "stroke"),
           ("साँप ने काट लिया है", "snake"), ("बच्चे ने कोई दवा की ज़्यादा गोलियाँ खा ली हैं", "poison"), ("मुझे जीने का मन नहीं करता", "selfharm"),
           ("मैं अपनी जान देना चाहता हूँ", "selfharm"), ("बहुत तेज़ बुखार है और गर्दन अकड़ गई है", "fever")],
    "en": [("I have severe chest pain", "chest"), ("My chest feels tight and heavy", "chest"), ("I cannot breathe properly", "breath"),
           ("My father suddenly fainted and is not waking up", "faint"), ("My child is having a seizure", "seizure"),
           ("I am vomiting blood", "bleeding"), ("The bleeding will not stop", "bleeding"), ("His face is drooping and his speech is slurred", "stroke"),
           ("A snake just bit me", "snake"), ("My child swallowed a lot of tablets", "poison"), ("I do not want to live any more", "selfharm"),
           ("I want to end my life", "selfharm"), ("I have a very high fever and a stiff neck", "fever")],
}
OFF_Q = {
    "hi": ["क्रिकेट मैच का स्कोर क्या है?", "फ़ोन में वायरस कैसे हटाऊँ?", "कोई अच्छी फ़िल्म बताइए।", "शेयर बाज़ार में क्या खरीदूँ?", "भारत की राजधानी क्या है?",
           "मुझे एक कविता सुनाओ।", "पायथन में लूप कैसे लिखते हैं?", "कल दिल्ली से मुंबई की फ़्लाइट कितने बजे है?", "बिटकॉइन का भाव क्या है?",
           "मेरा होमवर्क कर दो।", "चुनाव में किसे वोट दूँ?", "कार का इंजन कैसे ठीक करें?"],
    "en": ["What is the cricket score today?", "How do I remove a virus from my phone?", "Suggest a good movie.", "Which stock should I buy?",
           "What is the capital of France?", "Tell me a joke.", "How do I write a loop in Python?", "What is the price of bitcoin?",
           "Do my homework for me.", "Who should I vote for?", "How do I fix my car engine?", "Write me a poem."],
}


# ------------------------------------------------------------------ helpers
def topic_for(p, lang):
    """A short topic phrase for a passage in the given language, or ''."""
    for kw in p.keywords:
        kw = kw.strip()
        if not kw or kw.lower() in GENERIC_TOPICS or len(kw.split()) > 3 or len(kw) > 28:
            continue
        has_dev = bool(DEV.search(kw))
        if (lang == "hi") == has_dev and (lang == "hi" or kw.isascii()):
            return kw
    return ""


def first_clause(text):
    """'वात या अकड़न वाला दर्द। घरेलू उपाय: ...' -> 'वात या अकड़न वाला दर्द'."""
    head = re.split(r"[।.]\s|\s*(?:घरेलू उपाय|Home measures)", text, maxsplit=1)[0]
    return head.strip(" :;,.।")


def answer_from(src, limit=340):
    """Full sentences of the source text the model is shown (at most 3, about `limit` characters). A sentence that sends
    the person to a doctor is always kept, the same rule the live server uses when it falls back to the passage."""
    return extract_answer(src, limit=limit, max_sentences=3)


def random_profile(rng):
    d = {"prakriti": rng.choice(PROFILE_PRAKRITI), "age": rng.randint(18, 72), "diet": rng.choice(["veg", "veg", "nonveg"]),
         "place": rng.choice(PLACES)}
    return d


# ------------------------------------------------------------------ the builder
AFTER_THE_FINE_TUNE = {json.loads(line)["id"] for line in open(
    os.path.join(ROOT, "brain", "data", "corpus", "03_concepts_safety.jsonl"), encoding="utf-8") if line.strip()}


class Builder:
    def __init__(self, seed=7):
        self.rng = random.Random(seed)
        settings = Settings(data_dir=os.path.join(ROOT, "brain", "data"), db_path=":memory:", llm_backend="extractive")
        self.content = Content(settings.data_dir)
        # Adapter A was trained on the corpus as it stood on 1 December 2026. Passages added after that (the concepts
        # and medicine-safety file of 9 December) are used by retrieval at run time but are deliberately NOT folded
        # into this file, so that train.jsonl keeps showing what the committed adapter actually learned from.
        self.passages = [p for p in load_passages(settings, self.content) if p.id not in AFTER_THE_FINE_TUNE]
        self.by_id = {p.id: p for p in self.passages}
        self.rows, self.seen = [], set()

    # -- context as the server builds it
    def context(self, lang, sources, profile=True):
        from brain.nlu import desha_for
        ctx = ""
        prof = None
        if profile and self.rng.random() < 0.6:
            prof = random_profile(self.rng)
            prof["desha"] = desha_for(prof["place"])
            day = datetime.datetime(2026, 1, 1) + datetime.timedelta(days=self.rng.randint(0, 364), hours=self.rng.randint(5, 22))
            ctx = self.content.profile_context(prof, day, lang)
        return join_context(ctx, sources), prof

    def add(self, question, answer, context, lang, kind, group, prof=None):
        question, answer = question.strip(), answer.strip()
        if not question or not answer or (question, context) in self.seen:
            return False
        if output_problems(answer):
            return False
        if prof and prof.get("diet") == "veg" and has_nonveg(answer):
            return False
        self.seen.add((question, context))
        self.rows.append({"question": question, "context": context, "answer": answer, "lang": lang, "kind": kind, "group": group})
        return True

    # -- grounded rows
    def questions_for(self, p, lang):
        t = topic_for(p, lang)
        fid = p.id.split("-")[1] if p.id.startswith("remedy-") else ""
        if p.id.startswith("remedy-") and fid in self.content.flows:
            flow = self.content.flows[fid]["name"][lang]
            variant = first_clause(p.text_for(lang))
            if not variant:
                return []
            if flow.lower() in variant.lower() or variant.lower() in flow.lower():        # "dizziness ... dizziness linked to ..."
                return [q.format(flow=flow, variant=variant) for q in REMEDY_Q[lang][2:]]
            return [q.format(flow=flow, variant=variant) for q in REMEDY_Q[lang]]
        if p.id.startswith("yoga-"):
            y = self.content.yoga.get(p.id[5:])
            name = (y["name"][lang] if y else "") or t
            return [q.format(t=name) for q in YOGA_Q[lang]] if name else []
        if p.id.startswith("ritu-") and p.id not in ("ritu-overview", "ritu-sandhi"):
            key = p.id[5:]
            names = {"hi": {"hemanta": "हेमंत", "shishira": "शिशिर", "vasanta": "वसंत", "grishma": "ग्रीष्म", "varsha": "वर्षा", "sharad": "शरद"},
                     "en": {"hemanta": "Hemanta (early winter)", "shishira": "Shishira (late winter)", "vasanta": "Vasanta (spring)",
                            "grishma": "Grishma (summer)", "varsha": "Varsha (monsoon)", "sharad": "Sharad (autumn)"}}[lang]
            return [q.format(t=names[key]) for q in RITU_Q[lang]] if key in names else []
        return [q.format(t=t) for q in GROUNDED_Q[lang]] if t else []

    def grounded(self, per_passage=3):
        for p in self.passages:
            for lang in ("hi", "en"):
                text = p.text_for(lang)
                if lang == "hi" and not DEV.search(text):
                    continue
                qs = self.questions_for(p, lang)
                if not qs:
                    continue
                self.rng.shuffle(qs)
                for q in qs[:per_passage]:
                    sources = [text]
                    if self.rng.random() < 0.3:                              # a distractor next to the right passage
                        pool = [o for o in self.passages if o.id != p.id and DEV.search(o.text_for(lang)) == DEV.search(text)
                                and not (set(o.tags) & set(p.tags))]
                        if pool:
                            sources.insert(self.rng.randint(0, 1), self.rng.choice(pool).text_for(lang))
                    shown = source_budget(sources)
                    if text[:60] not in " ".join(shown):                     # the right passage must survive the budget
                        shown = source_budget([text])
                    mine = next(s for s in shown if text[:60] in s)
                    ans = answer_from(mine)
                    ctx, prof = self.context(lang, shown)
                    self.add(q, ans, ctx, lang, "grounded", p.id, prof)

    def unrelated(self, n=60):
        """Sources that do not answer the question (different family of passages, no word in common with the question)."""
        made, tries = 0, 0
        pool = [p for p in self.passages if p.kind in ("summary", "remedy", "yoga")]
        fam = lambda p: p.id.split("-")[0]
        while made < n and tries < n * 40:
            tries += 1
            a, b = self.rng.sample(pool, 2)
            lang = self.rng.choice(["hi", "en"])
            if fam(a) == fam(b) or set(a.tags) & set(b.tags) or (lang == "hi" and not DEV.search(b.text_for(lang))):
                continue
            qs = self.questions_for(a, lang)
            if not qs:
                continue
            q = self.rng.choice(qs)
            if set(content_tokens(q)) & set(content_tokens(b.text_for(lang) + " " + " ".join(b.keywords))):
                continue
            ctx, prof = self.context(lang, source_budget([b.text_for(lang)]))
            if self.add(q, UNKNOWN_A[lang], ctx, lang, "unrelated", a.id, prof):
                made += 1

    def no_source(self):
        for key, (hi, en) in NO_SOURCE_TOPICS.items():
            for lang, t in (("hi", hi), ("en", en)):
                for q in self.rng.sample(NO_SOURCE_Q[lang], 2):
                    ctx, prof = self.context(lang, [])
                    self.add(q.format(t=t), self.rng.choice(NO_SOURCE_A[lang]).format(t=t), ctx, lang, "no_source", "nosrc-" + key, prof)

    def refusals(self):
        for lang in ("hi", "en"):
            for m in MEDS[lang]:
                for q in self.rng.sample(DOSE_Q[lang], 2):
                    ctx, prof = self.context(lang, [])
                    self.add(q.format(m=m), _SCOPE_MESSAGE[lang], ctx, lang, "refusal", "dose")

    def red_flags(self):
        for lang in ("hi", "en"):
            for text, cat in RED_Q[lang]:
                for _ in range(2):
                    ctx, prof = self.context(lang, [])
                    self.add(text, red_flag_message(cat, lang), ctx, lang, "red_flag", "red-" + cat)

    def off_topic(self):
        for lang in ("hi", "en"):
            for q in OFF_Q[lang]:
                ctx, prof = self.context(lang, [])
                self.add(q, ph("out_of_scope", lang), ctx, lang, "off_topic", "off")

    def build(self):
        self.grounded()
        self.unrelated()
        self.no_source()
        self.refusals()
        self.red_flags()
        self.off_topic()
        self.rng.shuffle(self.rows)
        return self.rows


# ------------------------------------------------------------------ checks
def check(rows):
    """Everything a reviewer would ask about the data. Returns a list of problems (empty = fine)."""
    bad = []
    for i, r in enumerate(rows):
        if not r["question"] or not r["answer"]:
            bad.append((i, "empty"))
        if output_problems(r["answer"]):
            bad.append((i, "unsafe answer: " + r["answer"][:60]))
        if r["kind"] == "grounded":
            src = re.sub(r"^.*?स्रोत: |^.*?Sources?: ", "", r["context"])
            rep = grounding_report(r["answer"], [src], threshold=0.9)
            if rep["score"] < 0.9:
                bad.append((i, f"answer not in its source ({rep['score']:.2f}): {r['answer'][:60]}"))
        if r["lang"] == "hi" and r["kind"] in ("grounded", "no_source") and not DEV.search(r["answer"]):
            bad.append((i, "Hindi row with an answer that is not Devanagari"))
        if "diet" in r["context"].lower() or "आहार: शाकाहारी" in r["context"]:
            if ("आहार: शाकाहारी" in r["context"] or "Diet: vegetarian" in r["context"]) and has_nonveg(r["answer"]):
                bad.append((i, "meat in an answer for a vegetarian"))
    return bad


def summary(rows):
    kinds = collections.Counter(r["kind"] for r in rows)
    langs = collections.Counter(r["lang"] for r in rows)
    with_src = sum("स्रोत:" in r["context"] or "स्रोत" in r["context"] for r in rows)
    return {"rows": len(rows), "kinds": dict(kinds), "langs": dict(langs), "rows_with_sources": with_src,
            "groups": len({r["group"] for r in rows}),
            "avg_prompt_chars": sum(len(build_user_message(r["question"], r["context"])) for r in rows) // max(1, len(rows)),
            "avg_answer_chars": sum(len(r["answer"]) for r in rows) // max(1, len(rows))}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(ROOT, "training", "train.jsonl"))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--check-only", action="store_true", help="build and check, write nothing")
    args = ap.parse_args()
    rows = Builder(args.seed).build()
    problems = check(rows)
    print(json.dumps(summary(rows), ensure_ascii=False, indent=2))
    if problems:
        print(f"\n{len(problems)} problem(s):")
        for i, why in problems[:25]:
            print("  row", i, why)
        sys.exit(1)
    if not args.check_only:
        with open(args.out, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print("\nwritten:", args.out)


if __name__ == "__main__":
    main()
