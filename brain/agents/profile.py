"""
Profile agent: getting to know the person (name, age, diet, place), the prakriti test, and telling them the result.

Everything is asked one question at a time, by voice, and every step can be skipped or paused:
  "छोड़ो" skips a question, "रुकिए" pauses the flow, and the flow can be resumed later.
"""
import re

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
        if prof.get("name") or prof.get("onboarded") or prof.get("declined") or sess.get("offered_onboard") or turn.next == "listen":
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

    def onboarding_ask(self, turn: Turn):
        ob = turn.session["onboard"]
        wl = self._wl(turn)
        key = {"name": "onb_ask_name", "age": "onb_ask_age", "diet": "onb_ask_diet", "place": "onb_ask_place"}[ob["step"]]
        turn.say(ph(key, wl), kind="onboard", next="listen", address=(ob["step"] != "name"))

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
            elif step == "diet":
                value = parse_diet(turn.text)
            elif step == "place":
                value = clean_place(turn.text)
        if value is None and not skip:
            if ob["retry"] == 0:
                ob["retry"] = 1
                retry_key = {"name": "onb_name_retry", "age": "onb_age_retry", "diet": "onb_diet_retry", "place": "onb_ask_place"}[step]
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
        order = ["name", "age", "diet", "place"]
        nxt = order.index(step) + 1
        if nxt < len(order):
            ob["step"] = order[nxt]
            return self.onboarding_ask(turn)
        return self.onboarding_finish(turn)

    def onboarding_finish(self, turn: Turn):
        sess, wl = turn.session, self._wl(turn)
        sess.pop("onboard", None)
        sess["mode"] = "idle"
        self._save(turn, onboarded=True, lang=turn.lang)
        turn.log(self.name, "onboarding_done")
        if turn.profile.get("prakriti"):
            return turn.say(ph("profile_saved", wl), kind="onboard_done", address=True)
        sess["offer"] = {"kind": "ptest", "ask": "onb_ask_ptest"}
        turn.say(ph("onb_ask_ptest", wl, n=self.svc.ptest.n_questions), kind="onboard_done", next="listen", address=True)

    # ------------------------------------------------------------------ prakriti test
    def ptest_start(self, turn: Turn):
        sess = turn.session
        sess["ptest"] = {"order": list(self.svc.ptest.order), "i": 0, "answers": {}, "unclear": 0}
        sess["mode"] = "ptest"
        sess.pop("offer", None)
        turn.log(self.name, "ptest_start", n=len(sess["ptest"]["order"]))
        self.ptest_ask(turn, intro=ph("pt_start", self._wl(turn)))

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
        res = self.svc.ptest.score(pt["answers"])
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
            return turn.say(ph(key, wl, n=self.svc.ptest.n_questions), kind="repeat", next="listen")
        if key:
            return turn.say(ph(key, wl), kind="repeat", next="listen")
        turn.say(ph("sx_offer_more", wl), kind="repeat", next="listen")
