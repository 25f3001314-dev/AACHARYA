"""
Content: the data files, the calendar (season, time of day), and the passages that retrieval searches.

  data/corpus/*.jsonl          classical-source summaries (one passage per line)
  data/symptom_flows.json      13 guided symptom flows (red flags, cross-questions, possible causes, home remedies)
  data/yoga.json               13 yoga / pranayama practices
  data/prakriti_info.json      what each prakriti type means, with food and routine suggestions
  data/prakriti_questionnaire.json   the 62-item self-assessment

Passages for remedies, yoga and prakriti are generated here from the JSON files, so a single edit to the data
changes what the symptom flows say AND what retrieval finds. Nothing is invented in code.
"""
import datetime as _dt
import json
import os
from typing import Dict, List, Optional

from .nlu import DESHA_EN, DESHA_HI, desha_for
from .prompt import build_context
from .retrieval import Passage, load_corpus
from .safety import has_nonveg

# ------------------------------------------------------------------ calendar
# (month, day) when the season starts; Hemanta continues across New Year until 14 January.
_RITU = [
    ((1, 15), "shishira", "शिशिर", "Shishira (late winter)"),
    ((3, 15), "vasanta", "वसंत", "Vasanta (spring)"),
    ((5, 15), "grishma", "ग्रीष्म", "Grishma (summer)"),
    ((7, 15), "varsha", "वर्षा", "Varsha (monsoon)"),
    ((9, 15), "sharad", "शरद", "Sharad (autumn)"),
    ((11, 15), "hemanta", "हेमंत", "Hemanta (early winter)"),
]


def ritu_for(day: _dt.date) -> dict:
    md = (day.month, day.day)
    chosen = _RITU[-1]            # before 15 January we are still in Hemanta
    for entry in _RITU:
        if md >= entry[0]:
            chosen = entry
    return {"key": chosen[1], "hi": chosen[2], "en": chosen[3]}


# dosha clock of the day: (from hour, key, Hindi, English)
_KAAL = [
    (2, "predawn", "ब्रह्म मुहूर्त (वात काल)", "pre-dawn (vata time)"),
    (6, "morning", "प्रातःकाल (कफ काल)", "morning (kapha time)"),
    (10, "midday", "मध्याह्न (पित्त काल)", "midday (pitta time)"),
    (14, "afternoon", "अपराह्न (वात काल)", "afternoon (vata time)"),
    (18, "evening", "सायंकाल (कफ काल)", "evening (kapha time)"),
    (22, "night", "रात्रि (पित्त काल)", "night (pitta time)"),
]


def kaal_for(hour: int) -> dict:
    chosen = _KAAL[-1]            # 22:00 to 02:00 is night
    for entry in _KAAL:
        if hour >= entry[0]:
            chosen = entry
    return {"key": chosen[1], "hi": chosen[2], "en": chosen[3]}


def local_now(settings, utc: Optional[_dt.datetime] = None) -> _dt.datetime:
    utc = utc or _dt.datetime.now(_dt.timezone.utc).replace(tzinfo=None)
    return utc + _dt.timedelta(minutes=getattr(settings, "tz_offset_min", 330))


# ------------------------------------------------------------------ loading
def _load_json(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _as_list(v) -> List[str]:
    if not v:
        return []
    return list(v) if isinstance(v, (list, tuple)) else [v]


class Content:
    """All static content, loaded once."""

    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        flows = _load_json(os.path.join(data_dir, "symptom_flows.json"))
        self.flows_intro = flows.get("intro", {})
        self.flows: Dict[str, dict] = {f["id"]: f for f in flows["flows"]}
        self.yoga: Dict[str, dict] = {y["id"]: y for y in _load_json(os.path.join(data_dir, "yoga.json"))["items"]}
        info = _load_json(os.path.join(data_dir, "prakriti_info.json"))
        self.prakriti_labels: Dict[str, dict] = info["labels"]
        self.prakriti_note = info.get("note", {})
        self.questionnaire = _load_json(os.path.join(data_dir, "prakriti_questionnaire.json"))

    # ---- lookups
    def prakriti_name(self, label: str, lang: str = "hi") -> str:
        d = self.prakriti_labels.get(label)
        if not d:
            return ""
        return d["name"].get("hi" if lang == "hi" else "en", "")

    def prakriti_parts(self, label: str) -> List[str]:
        """'vata-pitta' -> ['vata', 'pitta']; 'tridosha' -> all three."""
        if not label:
            return []
        if label == "tridosha":
            return ["vata", "pitta", "kapha"]
        return label.split("-")

    # ---- the one-line profile used in prompts (identical wording in training data and at run time)
    def profile_context(self, profile: dict, now: _dt.datetime, lang: str) -> str:
        profile = profile or {}
        wl = "hi" if lang == "hi" else "en"
        diet = {"veg": ("शाकाहारी", "vegetarian"), "nonveg": ("मांसाहारी", "non-vegetarian")}.get(profile.get("diet", ""))
        desha = profile.get("desha") or ""
        desha_txt = (DESHA_HI if wl == "hi" else DESHA_EN).get(desha, "") if desha else ""
        return build_context(
            prakriti=self.prakriti_name(profile.get("prakriti", ""), wl),
            ritu=ritu_for(now.date())["hi" if wl == "hi" else "en"],
            desha=desha_txt,
            kaal=kaal_for(now.hour)["hi" if wl == "hi" else "en"],
            age=profile.get("age"),
            diet=(diet[0] if wl == "hi" else diet[1]) if diet else "",
            lang=wl)


# ------------------------------------------------------------------ passages generated from the data files
_GEN_LICENSE = "Summary written for this project (MIT)"


def _join(items: List[str], n: int) -> str:
    return " ".join(i.rstrip("।. ") + ("।" if _is_hi(i) else ".") for i in items[:n])


def _is_hi(text: str) -> bool:
    return any("ऀ" <= ch <= "ॿ" for ch in text)


def _tag_diet(tags: List[str], *texts: str) -> List[str]:
    return tags + ["nonveg"] if any(has_nonveg(t) for t in texts) and "nonveg" not in tags else tags


def remedy_passages(content: Content) -> List[Passage]:
    out = []
    for fid, f in content.flows.items():
        for c in f["causes"]:
            if not c["remedies"]["en"]:
                continue
            en = (f"{c['name']['en']}. Home measures: {_join(c['remedies']['en'], 4)} "
                  f"Avoid: {_join(c['avoid']['en'], 1)} {f['see_short']['en']}")
            hi = (f"{c['name']['hi']}। घरेलू उपाय: {_join(c['remedies']['hi'], 4)} "
                  f"परहेज़: {_join(c['avoid']['hi'], 1)} {f['see_short']['hi']}")
            tags = [fid, c["id"], "remedy"] + ([c["dosha"]] if c.get("dosha") else [])
            out.append(Passage(
                id=f"remedy-{fid}-{c['id']}", text=en, text_hi=hi, work="Traditional household practice",
                locator=f"{f['name']['en']} - {c['name']['en']}", kind="remedy",
                tags=_tag_diet(tags, en), keywords=list(f["triggers"]) + [c["name"]["hi"], c["name"]["en"]],
                license=_GEN_LICENSE, verified=False))
    return out


def yoga_passages(content: Content) -> List[Passage]:
    out = []
    for yid, y in content.yoga.items():
        en = (f"{y['name']['en']} ({y['type']}), {y['time']['en']}. {_join(y['steps']['en'], 5)} "
              f"{y['benefit']['en']} {_join(y['avoid_if']['en'], 1)}")
        hi = (f"{y['name']['hi']} ({y['type']}), {y['time']['hi']}। {_join(y['steps']['hi'], 5)} "
              f"{y['benefit']['hi']} {_join(y['avoid_if']['hi'], 1)}")
        tags = ["yoga", y["type"], yid] + list(y.get("doshas", [])) + list(y.get("good_for", []))
        out.append(Passage(
            id=f"yoga-{yid}", text=en, text_hi=hi, work="Traditional yoga practice", locator=y["name"]["en"],
            kind="yoga", tags=tags, keywords=[y["name"]["hi"], y["name"]["en"], "yoga", "योग", "pranayama", "प्राणायाम", "आसन"],
            license=_GEN_LICENSE, verified=False))
    return out


def prakriti_passages(content: Content) -> List[Passage]:
    out = []
    for label, d in content.prakriti_labels.items():
        en = (f"{d['name']['en']} prakriti. {d['summary']['en']} Helpful: {_join(d['do']['en'], 3)} "
              f"{' '.join(_as_list(d.get('avoid', {}).get('en')))}")
        hi = (f"{d['name']['hi']} प्रकृति। {d['summary']['hi']} सहायक: {_join(d['do']['hi'], 3)} "
              f"{' '.join(_as_list(d.get('avoid', {}).get('hi')))}")
        tags = ["prakriti", "ahara", "dinacharya"] + content.prakriti_parts(label)
        out.append(Passage(
            id=f"prakriti-{label}", text=en, text_hi=hi, work="Ayurvedic prakriti guidance (project summary)",
            locator=d["name"]["en"], kind="summary", tags=_tag_diet(tags, en),
            keywords=["prakriti", "प्रकृति", "body type", "स्वभाव", d["name"]["hi"], d["name"]["en"]],
            license=_GEN_LICENSE, verified=False))
    return out


def load_passages(settings, content: Content) -> List[Passage]:
    """Corpus files plus generated passages. corpus_mode='reviewed' keeps only passages marked verified."""
    passages = load_corpus(os.path.join(settings.data_dir, "corpus"))
    passages += remedy_passages(content) + yoga_passages(content) + prakriti_passages(content)
    ids = set()
    for p in passages:
        if p.id in ids:
            raise ValueError(f"duplicate passage id: {p.id}")
        ids.add(p.id)
    if getattr(settings, "corpus_mode", "all") == "reviewed":
        passages = [p for p in passages if p.verified]
    return passages


def desha_label(place: str, lang: str = "hi") -> str:
    kind = desha_for(place)
    return (DESHA_HI if lang == "hi" else DESHA_EN)[kind]
