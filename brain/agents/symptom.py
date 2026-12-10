"""
Symptom agent: the guided flow the doctors asked for.

  1. one combined question about danger signs (red flags). A "yes" leads to the signs one by one:
       emergency level  -> the emergency message (112), nothing else
       "see a doctor soon" level -> advice to see a doctor, no home remedies
  2. weighted cross-questions, stopping early once one possible cause clearly leads
  3. how long the problem has lasted
  4. the most likely cause, why, three home remedies, what to avoid, when to see a doctor, a short note that this is a
     guess and not a diagnosis, and an offer of yoga for the problem

Pregnancy and "my child is ill" only go through step 1 and then get "please see a doctor", never remedies.
Everything said comes from data/symptom_flows.json.
"""
from ..nlu import parse_duration_days
from ..phrases import ph
from ..safety import low_mood
from ..safety import GUESS_NOTE, red_flag_message
from .base import Agent, Turn
from .safety_agent import risk_flags

MIN_ANSWERED = 4          # ask at least this many cross-questions before stopping early
LEAD_TO_STOP = 3.0        # ... and stop when the best cause leads the second by this much
MIN_EVIDENCE = 2.0        # a best cause with less evidence than this is not reported


class SymptomAgent(Agent):
    name = "symptom"

    # ------------------------------------------------------------------ start
    def start(self, turn: Turn, fid: str):
        f = self.content.flows[fid]
        flags = risk_flags(turn)
        restricted = "preg" if "pregnancy" in flags else ("child" if ("child" in flags or self._tiny(turn)) else "")
        dur = parse_duration_days(turn.text)
        turn.session["symptom"] = st = {
            "id": fid, "stage": "rf_group", "rf_i": 0, "q": [q["id"] for q in f["questions"]], "q_i": 0,
            "scores": {c["id"]: float(c.get("prior", 0)) for c in f["causes"]}, "answered": 0,
            "dur": dur, "restricted": restricted, "unclear": 0}
        turn.session["mode"] = "symptom"
        turn.session.pop("offer", None)
        self._answer_from_the_complaint(turn, st, f)
        turn.log(self.name, "start", flow=fid, restricted=restricted, duration_days=dur,
                 prefilled=st.get("prefilled", []))
        if not f["red_flags"]:
            st["stage"] = "q"
        intro = ph("sx_start", turn.wlang, name=f["name"][turn.wlang])
        if low_mood(turn.text) or (turn.wtext != turn.text and low_mood(turn.wtext)):
            # Somebody who has just said they feel low is answered before they are questioned. The screening
            # questions still follow; they simply do not come first, and not in silence.
            intro = ph("low_mood_note", turn.wlang) + " " + intro
            turn.log(self.name, "low_mood_noted")
        self._ask(turn, intro=intro)

    @staticmethod
    def _answer_from_the_complaint(turn: Turn, st: dict, f: dict):
        """Score, and then skip, any question the opening sentence has already answered.

        A vaidya testing this wrote "खांसी हो रही है गले में कफ है" and was then asked "is the cough dry, with no
        phlegm?" — a question she had just answered in the same breath. Worse, a careless reply to it produced
        वातज कास for what is plainly कफज. Her other note was that there are too many questions; this is the same
        fault seen from the other side.

        Only unmistakable words count, and only from the person's own opening sentence. Anything the complaint does
        not settle is still asked."""
        text = f"{turn.text} {turn.wtext}".lower()
        keep, done = [], []
        for qid in st["q"]:
            q = next(x for x in f["questions"] if x["id"] == qid)
            yes_words = q.get("already_yes") or []
            no_words = q.get("already_no") or []
            said = ("yes" if any(w.lower() in text for w in yes_words)
                    else "no" if any(w.lower() in text for w in no_words) else None)
            if said is None:
                keep.append(qid)
                continue
            for cid, w in (q.get(said) or {}).items():
                st["scores"][cid] = st["scores"].get(cid, 0.0) + w
            st["answered"] += 1
            done.append(f"{qid}={said}")
        st["q"], st["prefilled"] = keep, done

    @staticmethod
    def _tiny(turn: Turn) -> bool:
        age = turn.profile.get("age")
        return isinstance(age, int) and age < 5

    # ------------------------------------------------------------------ asking
    def _ask(self, turn: Turn, intro: str = ""):
        st = turn.session["symptom"]
        f = self.content.flows[st["id"]]
        wl = turn.wlang
        parts = [intro] if intro else []
        if st["stage"] == "rf_group":
            parts.append(ph("sx_rf_head", wl))
            parts += [rf["q"][wl] for rf in f["red_flags"]]
            parts.append(ph("sx_rf_tail", wl))
        elif st["stage"] == "rf_each":
            parts.append(f["red_flags"][st["rf_i"]]["q"][wl])
        elif st["stage"] == "q":
            qid = st["q"][st["q_i"]]
            parts.append(next(q for q in f["questions"] if q["id"] == qid)["q"][wl])
        elif st["stage"] == "dur":
            parts.append(ph("sx_ask_duration", wl))
        turn.say(" ".join(p for p in parts if p), kind="symptom_q", next="listen")

    def reask(self, turn: Turn):
        self._ask(turn)

    # ------------------------------------------------------------------ each answer
    def step(self, turn: Turn):
        st = turn.session["symptom"]
        f = self.content.flows[st["id"]]
        wl = turn.wlang
        yn = turn.yesno()
        if yn == "stop":
            self._end(turn)
            return turn.say(ph("sx_cancel", wl), kind="paused")
        if yn == "repeat":
            return self._ask(turn)
        stage = st["stage"]
        if stage == "rf_group":
            return self._step_group(turn, st, f, yn)
        if stage == "rf_each":
            return self._step_each(turn, st, f, yn)
        if stage == "q":
            return self._step_question(turn, st, f, yn)
        return self._step_duration(turn, st, f)

    def _unclear(self, turn: Turn, st: dict) -> bool:
        """True when the answer should be asked again; False after the second unclear answer."""
        st["unclear"] += 1
        if st["unclear"] < 2:
            self._ask(turn, intro=ph("unclear_yesno", turn.wlang))
            return True
        st["unclear"] = 0
        return False

    def _step_group(self, turn, st, f, yn):
        if yn in ("yes",):
            st["stage"], st["rf_i"], st["unclear"] = "rf_each", 0, 0
            return self._ask(turn, intro=ph("sx_rf_each", turn.wlang))
        if yn in ("no", "skip"):
            st["unclear"] = 0
            return self._after_red_flags(turn, st, f)
        if self._unclear(turn, st):
            return
        st["stage"] = "rf_each"                    # cannot tell: go through the danger signs one by one, to be safe
        st["rf_i"] = 0
        self._ask(turn, intro=ph("sx_rf_each", turn.wlang))

    def _step_each(self, turn, st, f, yn):
        rf = f["red_flags"][st["rf_i"]]
        wl = turn.wlang
        said_yes = yn == "yes"
        if yn not in ("yes", "no", "skip"):
            if self._unclear(turn, st):
                return
            said_yes = True                        # twice unclear on a danger sign: take it seriously
            soft = True
        else:
            soft = False
            st["unclear"] = 0
        if said_yes:
            turn.log(self.name, "red_flag", flow=f["id"], sign=rf["id"], level=rf["level"], unclear=soft)
            self._end(turn)
            if rf["level"] == "emergency" and not soft:
                cat = "selfharm" if rf["category"] == "selfharm" else "default"
                return turn.say(red_flag_message(cat, turn.lang), kind="emergency_selfharm" if cat == "selfharm" else "emergency",
                                native=True)
            return turn.say(ph("sx_rf_soon", wl) + " " + f["see_short"][wl], kind="red_flag_soon")
        st["rf_i"] += 1
        if st["rf_i"] < len(f["red_flags"]):
            return self._ask(turn)
        self._after_red_flags(turn, st, f)

    def _after_red_flags(self, turn, st, f):
        wl = turn.wlang
        if st["restricted"]:
            self._end(turn)
            key = "sx_restricted_preg" if st["restricted"] == "preg" else "sx_restricted_child"
            turn.say(ph(key, wl) + " " + f["see_short"][wl], kind="caution")
            return turn.log(self.name, "restricted", why=st["restricted"])
        st["stage"] = "q"
        st["q_i"] = 0
        self._ask(turn)

    def _step_question(self, turn, st, f, yn):
        qid = st["q"][st["q_i"]]
        q = next(x for x in f["questions"] if x["id"] == qid)
        if yn in ("yes", "no"):
            for cid, w in q[yn].items():
                st["scores"][cid] = st["scores"].get(cid, 0.0) + w
            st["answered"] += 1
            st["unclear"] = 0
        elif yn == "skip":
            st["unclear"] = 0
        else:
            if self._unclear(turn, st):
                return
        st["q_i"] += 1
        if st["q_i"] >= len(st["q"]) or self._confident(st):
            return self._after_questions(turn, st, f)
        self._ask(turn)

    @staticmethod
    def _confident(st: dict) -> bool:
        if st["answered"] < MIN_ANSWERED:
            return False
        top = sorted(st["scores"].values(), reverse=True)
        return len(top) < 2 or top[0] - top[1] >= LEAD_TO_STOP

    def _after_questions(self, turn, st, f):
        if st["dur"] is None:
            st["stage"], st["unclear"] = "dur", 0
            return self._ask(turn)
        self._result(turn, st, f)

    def _step_duration(self, turn, st, f):
        d = parse_duration_days(turn.text)
        if d is None:
            if st["unclear"] == 0:
                st["unclear"] = 1
                return turn.say(ph("sx_duration_retry", turn.wlang), kind="symptom_q", next="listen")
        st["dur"] = d
        self._result(turn, st, f)

    # ------------------------------------------------------------------ the answer
    def _result(self, turn: Turn, st: dict, f: dict):
        wl = turn.wlang
        causes = f["causes"]
        order = {c["id"]: i for i, c in enumerate(causes)}
        ranked = sorted(causes, key=lambda c: (-st["scores"].get(c["id"], 0.0), order[c["id"]]))
        top = ranked[0]
        top_score = st["scores"].get(top["id"], 0.0)
        dur = st["dur"]
        self._end(turn)
        turn.log(self.name, "result", flow=f["id"], cause=top["id"], score=top_score,
                 scores={k: round(v, 1) for k, v in st["scores"].items()}, duration_days=dur)
        long_note = ""
        if dur is not None and dur > f["duration_alert_days"]:
            long_note = ph("sx_long", wl, d=int(round(dur)))
        if top_score < MIN_EVIDENCE:
            parts = [ph("sx_no_clear", wl)]
            if long_note:
                parts.append(long_note)
            parts += [f["see_short"][wl], GUESS_NOTE[wl]]
            return turn.say(" ".join(parts), kind="symptom_result", address=True)

        parts = [ph("sx_found", wl, cause=top["name"][wl]), top["why"][wl]]
        second = ranked[1] if len(ranked) > 1 else None
        if second and st["scores"].get(second["id"], 0.0) >= 3 and top_score - st["scores"][second["id"]] <= 1:
            parts.append(ph("sx_also", wl, cause=second["name"][wl]))
        if top.get("needs_test"):
            parts.append(ph("sx_needs_test", wl))
        label = turn.profile.get("prakriti", "")
        if top.get("dosha") and top["dosha"] in self.content.prakriti_parts(label):
            parts.append(ph("sx_dosha_note", wl, dosha=self.content.prakriti_name(top["dosha"], wl)))
        parts.append(ph("sx_now" if top.get("needs_test") else "sx_remedies", wl) + " " + " ".join(top["remedies"][wl][:3]))
        if top["avoid"][wl]:
            parts.append(ph("sx_avoid", wl) + " " + top["avoid"][wl][0])
        if long_note:
            parts.append(long_note)
        parts += [f["see_short"][wl], GUESS_NOTE[wl]]
        yoga_ids = [y for y in top.get("yoga", []) if y in self.content.yoga]
        nxt = "idle"
        if yoga_ids:
            parts.append(ph("sx_offer_yoga", wl))
            turn.session["offer"] = {"kind": "yoga", "ids": yoga_ids, "flow": f["id"], "ask": "sx_offer_yoga"}
            nxt = "listen"
        turn.citations.append({"id": f"remedy-{f['id']}-{top['id']}", "work": "Traditional household practice",
                               "locator": f"{f['name']['en']} - {top['name']['en']}", "kind": "remedy",
                               "license": "Summary written for this project (MIT)", "verified": False, "url": ""})
        turn.say(" ".join(parts), kind="symptom_result", next=nxt, address=True)

    @staticmethod
    def _end(turn: Turn):
        turn.session.pop("symptom", None)
        turn.session["mode"] = "idle"
