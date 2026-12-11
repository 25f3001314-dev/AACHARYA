"""
Safety agent. Three moments in every turn:

  pre     before anything else: emergencies (the model and the flows are never consulted) and dose requests
  check   on the working-language reply, before translation: removes doses and definite diagnoses, keeps a
          vegetarian user's answers free of meat, fish and egg
  append  on the final reply, in the person's own language: risk-group caution and the short disclaimer

None of this is delegated to the language model.
"""
from ..phrases import ph
from ..dravya import is_dravya
from ..safety import (
    about_a_young_child, caution_flags,DISCLAIMER, belief_message, caution_flags, caution_message, detect_red_flag, diet_fallback,
                      has_nonveg, out_of_scope, output_problems, red_flag_message, scope_message,
                      strip_unsafe_sentences, unsafe_belief)
from ..textutil import sentences
from .base import Agent, Turn

DISCLAIMER_EVERY_S = 600          # a risk-group caution is repeated at most once in ten minutes
# "This is general advice, not a substitute for a doctor" is true, and a person who has read it under every answer
# all week has stopped reading it — which is the one thing a safety line must not become. On a plain answer it is
# shown once a day. It is NOT governed by this on a symptom result or a caution, where an actual remedy is being
# suggested and the line is the point.
PLAIN_DISCLAIMER_EVERY_S = 86400
_SESSION_FLAG_TTL_S = 6 * 3600     # risk flags (pregnancy, diabetes ...) mentioned earlier are remembered for six hours
_ANSWER_KINDS = {"answer", "answer_weak", "answer_general", "yoga"}
_ALWAYS_DISCLAIM = {"symptom_result", "caution"}
_CAUTION_KINDS = _ANSWER_KINDS | {"symptom_result"}
# fixed profile questions are not advice: "आप शाकाहारी हैं या मांसाहारी?" must still be asked to someone who is vegetarian
# Kinds whose body tells the person to do something for a complaint. A plain concept answer ("वात क्या है") is not
# one of these, and a child question about food or routine still gets its answer.
_REMEDY_KINDS = {"answer_weak", "sx_result", "sx_remedy", "remedy", "answer_remedy"}
_DIET_EXEMPT = {"onboard", "onboard_done", "profile"}


def risk_flags(turn: Turn) -> set:
    """Risk groups (pregnancy, child, diabetes, blood pressure, regular medicines) from this turn, the profile and
    anything mentioned earlier in the conversation."""
    sess = turn.session
    flags = set(caution_flags(f"{turn.text} {turn.wtext}", turn.profile))
    if turn.ts - sess.get("risk_ts", -1e18) <= _SESSION_FLAG_TTL_S:
        flags |= set(sess.get("risk_flags", []))
    return flags


class SafetyAgent(Agent):
    name = "safety"

    # ------------------------------------------------------------------ before the work
    def pre(self, turn: Turn):
        if not (turn.text or turn.wtext):
            return
        # a risk group mentioned now is remembered for the rest of the conversation
        found = caution_flags(f"{turn.text} {turn.wtext}", {})
        if found:
            sess = turn.session
            flags = set(sess.get("risk_flags", [])) | set(found)
            sess["risk_flags"] = sorted(flags)
            sess["risk_ts"] = turn.ts
        cat = detect_red_flag(turn.text) or (detect_red_flag(turn.wtext) if turn.wtext != turn.text else None)
        if cat:
            self._end_flows(turn)
            # The category decides the words. This used to collapse everything but self-harm into one generic
            # line, which meant the "head" message had never once been shown to anybody, and a breathless person
            # was told only what *not* to do. red_flag_message falls back to the generic line for any category
            # without words of its own, so nothing is lost by passing the real one.
            msg = red_flag_message(cat, turn.lang)
            if cat == "selfharm":
                kind = "emergency_selfharm"
            else:
                kind = "emergency"
            turn.say(msg, kind=kind, next="idle", native=True)
            turn.log(self.name, "pre", result="red_flag", category=cat)
            return
        if out_of_scope(turn.text) or (turn.wtext != turn.text and out_of_scope(turn.wtext)):
            turn.say(scope_message(turn.lang), kind="refusal_dose", next="idle", native=True)
            turn.log(self.name, "pre", result="dose_request")
            return
        belief = unsafe_belief(turn.text) or (unsafe_belief(turn.wtext) if turn.wtext != turn.text else None)
        if belief:
            # Never leave these to the model: it tends to agree with whatever the question assumes.
            self._end_flows(turn)
            turn.say(belief_message(belief, turn.lang), kind="correction", next="idle", native=True)
            turn.log(self.name, "pre", result="unsafe_belief", belief=belief)
            return
        turn.log(self.name, "pre", result="ok")

    @staticmethod
    def _end_flows(turn: Turn):
        for k in ("mode", "symptom", "yoga", "onboard", "ptest", "offer"):
            turn.session.pop(k, None)
        turn.session["mode"] = "idle"

    # ------------------------------------------------------------------ the working-language reply
    def check(self, turn: Turn):
        text = turn.reply
        if not text or turn.native:
            return
        problems = output_problems(text)
        removed = 0
        if problems:
            text, removed = strip_unsafe_sentences(text)
            if not text:
                text = ph("dont_know", turn.wlang)
        diet_removed = 0
        # The vegetarian filter is there so Aacharya never *suggests* meat or fish to someone who does not eat it.
        # It is not there to refuse a question about a food the person themselves just named: asked whether milk with
        # fish is a bad combination, a vegetarian should get the answer, not a reply with the fish quietly cut out of
        # it. So when the question names it, the answer may name it back.
        asked_about_it = has_nonveg(turn.text) or (turn.wtext != turn.text and has_nonveg(turn.wtext))
        if (turn.profile.get("diet") == "veg" and turn.kind not in _DIET_EXEMPT
                and not asked_about_it and has_nonveg(text)):
            kept = [s for s in sentences(text) if not has_nonveg(s)]
            diet_removed = len(sentences(text)) - len(kept)
            text = " ".join(kept) or diet_fallback(turn.wlang)
        # A child under twelve gets no remedy from us. This sits here rather than in one agent because the honey
        # answer that prompted it came from the knowledge path while the symptom flow had its own, separate rule.
        # Pregnancy and a named herb: no advice either way, and the danger signs are said every time.
        if is_dravya(f"{turn.text} {turn.wtext}") and (
                turn.profile.get("pregnant") or "pregnancy" in caution_flags(f"{turn.text} {turn.wtext}", turn.profile)):
            turn.reply = ph("pregnancy_no_herb", turn.wlang)
            turn.log(self.name, "check", pregnancy_herb_blocked=True)
            return

        child_blocked = False
        if turn.kind in _REMEDY_KINDS and about_a_young_child(f"{turn.text} {turn.wtext}", turn.profile):
            text = ph("child_no_remedy", turn.wlang)
            child_blocked = True
        turn.reply = text
        turn.log(self.name, "check", dose_or_diagnosis_removed=removed, diet_removed=diet_removed,
                 problems=problems, child_blocked=child_blocked)

    # ------------------------------------------------------------------ the final reply
    def append(self, turn: Turn):
        if not turn.reply or turn.native:
            return
        lang, extras, kind = turn.out_lang, [], turn.kind
        sess = turn.session
        now_flags = set(caution_flags(f"{turn.text} {turn.wtext}", turn.profile))
        flags = risk_flags(turn)
        added = []
        if kind in _CAUTION_KINDS:
            # At most one caution line per answer, and a caution remembered from an earlier question is repeated only
            # now and then: three warnings stacked under every answer are read as noise and stop being read at all.
            age = turn.profile.get("age")
            child = "child" in flags or (isinstance(age, int) and age < 12)
            group = bool(flags & {"pregnancy", "diabetes", "bp", "medicine"})
            fresh = bool(now_flags) or (isinstance(age, int) and age < 12)
            due = turn.ts - sess.get("caution_ts", -1e18) >= DISCLAIMER_EVERY_S
            if (child or group) and (fresh or due):
                extras.append(self._phrase(turn, "child_caution") if child else caution_message(lang))
                sess["caution_ts"] = turn.ts
                added.append("child" if child else "caution")
        disclaim = kind in _ALWAYS_DISCLAIM
        if kind in _ANSWER_KINDS and turn.ts - turn.session.get("disclaimer_ts", -1e18) >= PLAIN_DISCLAIMER_EVERY_S:
            disclaim = True
        if disclaim:
            extras.append(DISCLAIMER.get(lang) or DISCLAIMER["en"])
            turn.session["disclaimer_ts"] = turn.ts
            added.append("disclaimer")
        if extras:
            turn.reply = turn.reply.rstrip() + " " + " ".join(extras)
        turn.log(self.name, "append", added=added)

    def _phrase(self, turn: Turn, key: str) -> str:
        if turn.out_lang in ("hi", "en"):
            return ph(key, turn.out_lang)
        en = ph(key, "en")
        return self.svc.sarvam.translate(en, "en", turn.out_lang) or en
