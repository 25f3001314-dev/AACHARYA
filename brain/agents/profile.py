"""
Profile agent: getting to know the person (name, age, diet, place), the prakriti test, and telling them the result.

Everything is asked one question at a time, by voice, and every step can be skipped or paused:
  "छोड़ो" skips a question, "रुकिए" pauses the flow, and the flow can be resumed later.
"""
import re

from typing import Optional

from ..nlu import clean_place, desha_for, parse_age, parse_name
from ..phrases import ph
from .base import Agent, Turn

_NONVEG = re.compile(r"non[\s-]*veg|मांसाहार|नॉन\s*[-]?\s*वेज|नान\s*वेज|\bmeat\b|chicken|mutton|\bfish\b|मछली|चिकन|मटन|मीट|gosht|गोश्त|मांस", re.I)
_VEG = re.compile(r"\bveg\b|vegetarian|शाकाहार|शुद्ध|वेज|\bpure\b|शाकाहारी|\begg|अंडा|अंडे|saakahari|shakahari|sakahari", re.I)


def parse_diet(text: str):
    """'veg' or 'nonveg' or None. Egg-only eaters count as 'veg' (the safe side: no meat or fish is suggested)."""
    t = text or ""
    if _NONVEG.search(t):
        return "nonveg"
    if _VEG.search(t):
        return "veg"
    return None


_OTHER_SEX = re.compile(r"non[\s-]*binary|transgender|\bother\b|अन्य|ट्रांसजेंडर|किन्नर|\btrans\b", re.I)
_FEMALE = re.compile(r"female|woman|women|\bgirl\b|\blady\b|महिला|औरत|स्त्री|लडकी|बेटी|\bladki\b|\bmahila\b|\baurat\b|\bstri\b|^\s*f\s*$", re.I)
_MALE = re.compile(r"\bmale\b|\bman\b|\bboy\b|\bgentleman\b|पुरुष|आदमी|मर्द|लडका|\bladka\b|\bpurush\b|\baadmi\b|\badmi\b|\bmard\b|^\s*m\s*$", re.I)


def parse_sex(text: str):
    """'female', 'male', 'other' or None."""
    t = (text or "").replace("\u093c", "")          # drop the nukta, so लड़की and लडकी are one spelling
    if _OTHER_SEX.search(t):
        return "other"
    if _FEMALE.search(t):
        return "female"
    if _MALE.search(t):
        return "male"
    return None


# what the person is asked before their first question is answered; "diet" and "place" only come with an explicit "setup"
_INTAKE_ORDER = ["name", "age", "sex"]


class ProfileAgent(Agent):
    name = "profile"

    # ------------------------------------------------------------------ small helpers
    def _wl(self, turn: Turn) -> str:
        return turn.wlang

    def _save(self, turn: Turn, **fields):
        turn.profile.update(fields)

    def pause(self, turn: Turn):
        sess = turn.session
        mode = sess.get("mode")
        if mode in ("onboard", "ptest") and sess.get(mode):
            sess["paused"] = {"mode": mode, "state": sess.pop(mode)}
        else:
            sess.pop(mode, None)
        sess["mode"] = "idle"
        sess.pop("offer", None)
        key = "pt_paused" if mode == "ptest" else "wait_ok"
        turn.say(ph(key, self._wl(turn)), kind="paused", next="idle")
        turn.log(self.name, "pause", mode=mode)

    def resume(self, turn: Turn):
        sess = turn.session
        p = sess.pop("paused", None)
        if not p:
            return turn.say(ph("greet", self._wl(turn)), kind="greeting", address=True)
        sess[p["mode"]] = p["state"]
        sess["mode"] = p["mode"]
        turn.log(self.name, "resume", mode=p["mode"])
        if p["mode"] == "ptest":
            return self.ptest_ask(turn, intro=ph("pt_resume", self._wl(turn)))
        if p["mode"] == "symptom":
            self.svc.symptom.reask(turn)
            turn.reply = ph("sx_resume", self._wl(turn)) + " " + turn.reply
            return
        if p["mode"] == "yoga":
            return self.svc.yoga.reask(turn)
        return self.onboarding_ask(turn)

    # ------------------------------------------------------------------ greeting
    def greet(self, turn: Turn):
        prof, sess = turn.profile, turn.session
        wl = self._wl(turn)
        if self.needs_intake(turn):
            return self.intake_start(turn, hold=False)
        if not prof and not sess.get("paused"):
            return self.onboarding_start(turn, first=True)
        if sess.get("paused"):
            key = "pt_resume_offer" if sess["paused"]["mode"] == "ptest" else "onb_offer"
            sess["offer"] = {"kind": "resume", "ask": key}
            return turn.say(ph(key, wl), kind="greeting", next="listen", address=True)
        if not prof.get("onboarded") and not prof.get("declined") and not prof.get("name"):
            sess["offer"] = {"kind": "onboard", "ask": "onb_offer"}
            return turn.say(ph("onb_offer", wl), kind="greeting", next="listen")
        return turn.say(ph("greet", wl), kind="greeting", address=True)

    def offer_onboarding(self, turn: Turn):
        """Add a gentle invitation after an ordinary answer, once, to a person we know nothing about."""
        prof, sess = turn.profile, turn.session
        if (prof.get("name") or prof.get("onboarded") or prof.get("declined") or sess.get("offered_onboard") or turn.next == "listen"
                or (self.settings.intake_first and prof.get("intake_done"))):
            return
        sess["offered_onboard"] = True
        sess["offer"] = {"kind": "onboard", "ask": "onb_offer"}
        turn.reply = turn.reply.rstrip() + " " + ph("onb_offer", turn.wlang)
        turn.next = "listen"
        turn.log(self.name, "offer_onboarding")

    # ------------------------------------------------------------------ onboarding
    def onboarding_start(self, turn: Turn, first: bool = False):
        turn.session["onboard"] = {"step": "name", "retry": 0}
        turn.session["mode"] = "onboard"
        turn.session["offer"] = None
        turn.session.pop("offer", None)
        turn.log(self.name, "onboarding_start")
        if first:
            return turn.say(ph("greet_first", self._wl(turn)), kind="onboard", next="listen")
        return self.onboarding_ask(turn)

    _ASK_KEY = {"name": "onb_ask_name", "age": "onb_ask_age", "sex": "onb_ask_sex", "diet": "onb_ask_diet", "place": "onb_ask_place"}

    def _full_order(self):
        return ["name", "age", "sex", "diet", "place"] if self.settings.intake_first else ["name", "age", "diet", "place"]

    # ------------------------------------------------------------------ intake: introduce yourself, take the test, then be answered
    def needs_intake(self, turn: Turn) -> bool:
        """A person we know nothing about is asked who they are and takes the prakriti test before their first
        question is answered. Somebody who has a result, who has already been through this, who once said no to being
        asked, or whose flow is merely paused is left alone."""
        prof, sess = turn.profile, turn.session
        return bool(self.settings.intake_first and not prof.get("intake_done") and not prof.get("prakriti")
                    and not prof.get("declined") and not sess.get("paused"))

    def intake_start(self, turn: Turn, hold: bool = True):
        """Keep what was asked, ask for what we do not know yet (name, age, sex); onboarding_finish then starts the test."""
        sess, wl = turn.session, self._wl(turn)
        if hold and (turn.wtext or turn.text):
            sess["held"] = {"text": turn.text, "wtext": turn.wtext}
        order = [k for k in _INTAKE_ORDER if not turn.profile.get(k)]
        turn.profile["intake_done"] = True
        turn.log(self.name, "intake_start", asking=order, held=bool(sess.get("held")))
        if not order:
            return self._intake_ptest(turn)
        sess["onboard"] = {"step": order[0], "retry": 0, "order": order, "gate": True}
        sess["mode"] = "onboard"
        sess.pop("offer", None)
        if hold:
            text = ph("intake_intro", wl) + " " + ph(self._ASK_KEY[order[0]], wl)
        elif order[0] == "name":
            text = ph("greet_first", wl)               # a plain greeting from somebody new: introduce ourselves, ask the name
        else:
            text = ph(self._ASK_KEY[order[0]], wl)
        turn.say(text, kind="onboard", next="listen")

    def _intake_ptest(self, turn: Turn):
        turn.profile["lang"] = turn.lang
        self.ptest_start(turn, short=True, lead=ph("intake_ptest", self._wl(turn)))

    def onboarding_ask(self, turn: Turn):
        ob = turn.session["onboard"]
        key = self._ASK_KEY[ob["step"]]
        turn.say(ph(key, self._wl(turn)), kind="onboard", next="listen", address=(ob["step"] != "name"))

    def onboarding_reask(self, turn: Turn):
        """The person asked a question in the middle of onboarding and we answered it. Put the onboarding question
        back at the end of that answer and stay where we were, so neither the question nor the introduction is lost.
        Leaving the flow instead would strand them: the next word they say would be their diet or their town, and
        nothing would be expecting it."""
        ob = turn.session.get("onboard")
        if not ob or not turn.reply:
            return
        again = ph(self._ASK_KEY[ob["step"]], self._wl(turn))
        if again and again not in turn.reply:
            turn.reply = f"{turn.reply.rstrip()} {again}"
        turn.session["mode"] = "onboard"
        turn.next = "listen"

    def can_be_the_answer(self, turn: Turn) -> bool:
        """Could this message be an answer to the onboarding question we just asked?

        Onboarding used to consume whatever came next. Somebody who answered "सर्दी में क्या खाना चाहिए" to
        "शाकाहारी या मांसाहारी?" had their question swallowed and never answered, and "ठंड लग रही है" was saved as
        their city. A vaidya testing it reported exactly that: after name and age, nothing works.

        The four things we ask for have narrow shapes, so the parsers themselves can answer this. Place is the loose
        one — it accepts almost any word — so there a question word or a complaint is enough to rule it out."""
        sess = turn.session
        ob = sess.get("onboard") or {}
        step = ob.get("step")
        if not step:
            return True
        if turn.yesno() in ("yes", "no", "skip", "stop", "repeat"):
            return True
        if step == "name":
            return parse_name(turn.text) is not None
        if step == "age":
            return parse_age(turn.text) is not None
        if step == "sex":
            return parse_sex(turn.text) is not None or parse_sex(turn.wtext) is not None
        if step == "diet":
            return parse_diet(turn.text) is not None
        if step == "place":
            # clean_place takes almost any word, so it would have accepted "ठंड लग रही है" as a city. A message
            # about our own subject is not where somebody lives.
            router = getattr(self.svc, "router", None)
            if router is not None and router.is_about_our_subject(turn):
                return False
            return clean_place(turn.text) is not None
        return True

    def onboarding_step(self, turn: Turn):
        sess = turn.session
        ob = sess["onboard"]
        step, wl = ob["step"], self._wl(turn)
        yn = turn.yesno()
        if yn == "stop":
            return self.pause(turn)
        if yn == "repeat":
            return self.onboarding_ask(turn)
        skip = yn == "skip"
        value = None
        if not skip:
            if step == "name":
                value = parse_name(turn.text)
            elif step == "age":
                value = parse_age(turn.text)
            elif step == "sex":
                value = parse_sex(turn.text) or parse_sex(turn.wtext)
            elif step == "diet":
                value = parse_diet(turn.text)
            elif step == "place":
                value = clean_place(turn.text)
        if value is None and not skip:
            if ob["retry"] == 0:
                ob["retry"] = 1
                retry_key = {"name": "onb_name_retry", "age": "onb_age_retry", "sex": "onb_sex_retry", "diet": "onb_diet_retry", "place": "onb_ask_place"}[step]
                return turn.say(ph(retry_key, wl), kind="onboard", next="listen")
        ob["retry"] = 0
        if value is not None:
            if step == "place":
                self._save(turn, place=value, desha=desha_for(value))
            else:
                self._save(turn, **{step: value})
        elif step == "place" and self.settings.default_place:
            self._save(turn, place=self.settings.default_place, desha=desha_for(self.settings.default_place))
        turn.log(self.name, "onboarding_step", at=step, saved=value is not None)
        order = ob.get("order") or self._full_order()
        nxt = order.index(step) + 1
        if nxt < len(order):
            ob["step"] = order[nxt]
            return self.onboarding_ask(turn)
        return self.onboarding_finish(turn)

    def onboarding_finish(self, turn: Turn):
        sess, wl = turn.session, self._wl(turn)
        gate = (sess.pop("onboard", None) or {}).get("gate")
        sess["mode"] = "idle"
        self._save(turn, onboarded=True, lang=turn.lang)
        if gate and not turn.profile.get("prakriti"):
            return self._intake_ptest(turn)
        turn.log(self.name, "onboarding_done")
        if turn.profile.get("prakriti"):
            return turn.say(ph("profile_saved", wl), kind="onboard_done", address=True)
        sess["offer"] = {"kind": "ptest", "ask": "onb_ask_ptest"}
        turn.say(ph("onb_ask_ptest", wl, n=self.svc.ptest.n_short), kind="onboard_done", next="listen", address=True)

    # ------------------------------------------------------------------ prakriti test
    _FULL_WORDS = ("पूरा", "पूरी", "विस्तृत", "लंबा", "सारे सवाल", "सब सवाल", "full", "detailed", "complete test",
                   "long test", "poora", "pura")

    def wants_the_full_test(self, turn: Turn) -> bool:
        low = f"{turn.text} {turn.wtext}".lower()
        return any(w in low for w in self._FULL_WORDS)

    def ptest_start(self, turn: Turn, short: Optional[bool] = None, lead: str = ""):
        """The short test is the default: fifteen questions, five per dosha.

        Sixty-two questions read aloud one at a time is a long sitting, and a vaidya testing this said so directly.
        Anybody who asks for the full test still gets it — "पूरा प्रकृति परीक्षण"."""
        sess = turn.session
        if short is None:
            short = not self.wants_the_full_test(turn)
        sess["ptest"] = {"order": self.svc.ptest.order_for(short), "i": 0, "answers": {},
                         "unclear": 0, "short": short}
        sess["mode"] = "ptest"
        sess.pop("offer", None)
        turn.log(self.name, "ptest_start", n=len(sess["ptest"]["order"]), short=short)
        self.ptest_ask(turn, intro=(lead + " " if lead else "") + ph("pt_start", self._wl(turn)))

    def ptest_ask(self, turn: Turn, intro: str = ""):
        pt, wl = turn.session["ptest"], self._wl(turn)
        order, i = pt["order"], pt["i"]
        gid = order[i]
        parts = [intro] if intro else []
        n = len(order)
        if i == n // 2 and i > 0:
            parts.append(ph("pt_half", wl))
        elif i == n - 4:
            parts.append(ph("pt_almost", wl))
        if self.svc.ptest.groups[gid].sensitive:
            parts.append(ph("pt_private", wl))
        parts.append(ph("pt_q", wl, i=i + 1, n=n, q=self.svc.ptest.question(gid, wl)))
        turn.say(" ".join(p for p in parts if p), kind="ptest_q", next="listen")

    def ptest_progress(self, turn: Turn):
        """"कितने सवाल बाकी हैं?" in the middle of the test: say how many are left and ask the same question again."""
        pt = turn.session["ptest"]
        left = max(0, len(pt["order"]) - pt["i"])
        self.ptest_ask(turn, intro=ph("pt_left", self._wl(turn), n=left))

    def ptest_step(self, turn: Turn):
        pt = turn.session["ptest"]
        yn = turn.yesno()
        if yn == "stop":
            return self.pause(turn)
        if yn == "repeat":
            return self.ptest_ask(turn)
        gid = pt["order"][pt["i"]]
        if yn in ("yes", "no", "skip"):
            pt["answers"][gid] = yn
            pt["unclear"] = 0
            pt["i"] += 1
        else:
            pt["unclear"] += 1
            if pt["unclear"] < 2:
                return self.ptest_ask(turn, intro=ph("pt_unclear", self._wl(turn)))
            pt["answers"][gid] = "skip"
            pt["unclear"] = 0
            pt["i"] += 1
        if pt["i"] >= len(pt["order"]):
            return self.ptest_finish(turn)
        self.ptest_ask(turn)

    def ptest_finish(self, turn: Turn):
        sess, wl = turn.session, self._wl(turn)
        pt = sess.pop("ptest")
        sess["mode"] = "idle"
        res = self.svc.ptest.score(pt["answers"], short=bool(pt.get("short")))
        turn.log(self.name, "ptest_done", pct=res["pct"], label=res["label"], complete=res["complete"])
        if not res["complete"]:
            return turn.say(ph("pt_incomplete", wl), kind="ptest_result", address=True)
        if not res["label"]:
            return turn.say(ph("pt_inconclusive", wl), kind="ptest_result", address=True)
        label = res["label"]
        self._save(turn, prakriti=label, prakriti_pct=res["pct"], prakriti_on=turn.now.date().isoformat())
        info = self.content.prakriti_labels[label]
        pct = res["pct"]
        parts = [
            ph("pt_result_head", wl, label=self.content.prakriti_name(label, wl)),
            ph("pt_scores", wl, v=round(pct["vata"]), p=round(pct["pitta"]), k=round(pct["kapha"])),
            info["summary"][wl],
            ph("pt_do", wl) + " " + " ".join(info["do"][wl][:2]),
        ]
        avoid = info.get("avoid", {}).get(wl)
        if avoid:
            parts.append(avoid if isinstance(avoid, str) else " ".join(avoid))
        parts.append(ph("pt_note", wl))
        turn.say(" ".join(parts), kind="ptest_result", address=True)

    # ------------------------------------------------------------------ questions about the person
    def prakriti_query(self, turn: Turn):
        wl = self._wl(turn)
        label = turn.profile.get("prakriti")
        if label:
            info = self.content.prakriti_labels[label]
            text = ph("pt_have", wl, label=self.content.prakriti_name(label, wl)) + " " + info["summary"][wl]
            turn.session["offer"] = {"kind": "ptest", "ask": "pt_again"}
            return turn.say(text + " " + ph("pt_again", wl), kind="profile", next="listen", address=True)
        turn.session["offer"] = {"kind": "ptest", "ask": "pt_none"}
        turn.say(ph("pt_none", wl), kind="profile", next="listen")

    def name_query(self, turn: Turn):
        wl = self._wl(turn)
        name = turn.profile.get("name")
        if name:
            return turn.say(ph("name_is", wl, name=name), kind="profile")
        turn.session["mode"] = "onboard"
        turn.session["onboard"] = {"step": "name", "retry": 0}
        turn.say(ph("name_unknown", wl), kind="onboard", next="listen")

    def delete_ask(self, turn: Turn):
        turn.session["offer"] = {"kind": "delete", "ask": "delete_confirm"}
        turn.say(ph("delete_confirm", self._wl(turn)), kind="profile", next="listen")

    # ------------------------------------------------------------------ answers to yes/no offers
    def on_offer(self, turn: Turn, offer: dict, yn: str):
        wl, sess = self._wl(turn), turn.session
        kind = offer["kind"]
        turn.log(self.name, "offer", kind=kind, answer=yn)
        if kind == "onboard":
            if yn == "yes":
                return self.onboarding_start(turn)
            self._save(turn, declined=True)
            return turn.say(ph("onb_declined", wl), kind="profile")
        if kind == "ptest":
            if yn == "yes":
                return self.ptest_start(turn)
            return turn.say(ph("onb_done", wl), kind="profile")
        if kind == "resume":
            if yn == "yes":
                return self.resume(turn)
            sess.pop("paused", None)
            return turn.say(ph("greet", wl), kind="greeting", address=True)
        if kind == "delete":
            if yn == "yes":
                self.svc.store.delete_profile(turn.device_id)
                turn.profile.clear()
                sess.clear()
                turn.meta["wiped"] = True
                return turn.say(ph("deleted", wl), kind="profile")
            return turn.say(ph("delete_cancel", wl), kind="profile")
        turn.say(ph("greet", wl), kind="greeting")

    def ask_offer(self, turn: Turn, offer: dict):
        """Say the question of a pending offer again (after silence)."""
        key = offer.get("ask", "")
        wl = self._wl(turn)
        if key == "onb_ask_ptest":
            return turn.say(ph(key, wl, n=self.svc.ptest.n_short), kind="repeat", next="listen")
        if key:
            return turn.say(ph(key, wl), kind="repeat", next="listen")
        turn.say(ph("sx_offer_more", wl), kind="repeat", next="listen")
