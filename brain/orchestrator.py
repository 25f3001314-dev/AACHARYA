"""
The orchestrator: one conversation turn passes through a small team of agents.

    person's words
        |
    Language   which language? bring it into Hindi/English
        |
    Safety     emergency? dose request?  (answered at once, nothing else runs)
        |
    Router     what is being asked?
        |  profile / prakriti test      symptom questions      yoga       knowledge (RAG)
        |  (Profile agent)              (Symptom agent)        (Yoga)     Retriever -> Generator -> Verifier
        |
    Safety     remove doses/diagnoses, keep the diet, add caution and disclaimer
        |
    Language   back into the person's language
        |
    reply text + the agents' trace + citations

State is kept per device in SQLite (profile and conversation), so the keychain can ask one question at a time and
carry on the next time the person speaks. Every agent call is wrapped: a bug in one agent produces an apology and a
reset conversation, never a crash.
"""
import json
import os
import threading
from collections import defaultdict
from typing import Optional

from . import __version__
from .agents import FLOW_MODES, Reply, Services, Turn
from .agents.knowledge import KnowledgeAgent, LLMGuard
from .agents.kosha_agent import KoshaAgent
from .agents.roga_agent import RogaAgent
from .agents.language import LanguageAgent
from .agents.profile import ProfileAgent
from .agents.router import Router
from .agents.safety_agent import SafetyAgent
from .agents.symptom import SymptomAgent
from .agents.yoga import YogaAgent
from .config import Settings
from .content import Content, load_passages, local_now, ritu_for
from .enhance import Enhancer
from .gemini import Gemini
from .kosha import Kosha, load_kosha
from .roga import RogaBook, RogaSource, load_roga
from .llm import make_llm
from .nlu import extract_name_statement, split_questions
from .phrases import ph
from .prakriti import PrakritiTest
from .retrieval import HybridRetriever
from .sarvam import Sarvam
from .store import Store

FLOW_STALE_S = 30 * 60        # a question that was not answered for half an hour is forgotten
OFFER_STALE_S = 5 * 60


def _kosha_hindi(data_dir: str) -> dict:
    """Aacharya's own Hindi for the second source's principles, keyed by passage id."""
    path = os.path.join(data_dir, "kosha", "hindi.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return {("kosha-" + k): v for k, v in json.load(f).items()}


class Brain:
    def __init__(self, settings: Optional[Settings] = None, store=None, llm=None, sarvam=None, retriever=None, content=None, gemini=None):
        self.settings = settings or Settings()
        s = self.settings
        self.store = store or Store(s.db_path, s.log_turns, keep_history=s.history, history_max=s.history_max)
        self.content = content or Content(s.data_dir)
        self.passages = load_passages(s, self.content)
        self.retriever = retriever or HybridRetriever(self.passages, s.dense_model or None)
        self.guard = LLMGuard(llm or make_llm(s), deadline=s.llm_deadline, cool_down=s.llm_cooldown)
        self.sarvam = sarvam or Sarvam(s, cache=self.store)
        self.kosha = Kosha(load_kosha(os.path.join(s.data_dir, "kosha", "siddhanta_kosha.json"),
                                      hindi=_kosha_hindi(s.data_dir)))
        self.roga = RogaBook(load_roga(s.data_dir))
        self.roga_source = RogaSource(s.data_dir)
        self.gemini = gemini if gemini is not None else Gemini(s)
        self.enhancer = Enhancer(self.gemini, s)
        self.ptest = PrakritiTest(self.content.questionnaire)
        svc = Services(settings=s, content=self.content, store=self.store, retriever=self.retriever, llm=self.guard.llm,
                       sarvam=self.sarvam, ptest=self.ptest, llm_guard=self.guard, enhancer=self.enhancer, kosha=self.kosha,
                       roga=self.roga, roga_source=self.roga_source)
        self.svc = svc
        self.language = LanguageAgent(svc)
        self.safety = SafetyAgent(svc)
        self.router = Router(svc)
        svc.router = self.router
        self.profile = ProfileAgent(svc)
        self.symptom = SymptomAgent(svc)
        self.yoga = YogaAgent(svc)
        svc.symptom, svc.yoga = self.symptom, self.yoga
        self.kosha_agent = KoshaAgent(svc)
        svc.kosha_agent = self.kosha_agent
        self.roga_agent = RogaAgent(svc)
        svc.roga_agent = self.roga_agent
        self.knowledge = KnowledgeAgent(svc)
        self.enhancer.vocab_fn = self.knowledge._vocab
        self._locks = defaultdict(threading.Lock)
        self._locks_guard = threading.Lock()

    # ------------------------------------------------------------------ public API
    def chat(self, device_id: str, text: str, lang_hint: Optional[str] = None, now=None) -> Reply:
        device_id = (device_id or "anonymous")[:64]
        if not (text or "").strip():
            return self.on_silence(device_id, now=now)
        with self._lock(device_id):
            turn = self._new_turn(device_id, text, lang_hint, now)
            turn.session["silence"] = 0
            self._expire(turn)
            self._run("language", self.language.inbound, turn)
            turn.session["turns"] = turn.session.get("turns", 0) + 1
            self._run("safety", self.safety.pre, turn)
            if not turn.done:
                self._run("dispatch", self._dispatch, turn)
            return self._finish(turn)

    def on_silence(self, device_id: str, now=None) -> Reply:
        """The person was asked something and said nothing (or only noise). Ask again once, then wait politely."""
        device_id = (device_id or "anonymous")[:64]
        with self._lock(device_id):
            turn = self._new_turn(device_id, "", None, now)
            sess = turn.session
            turn.lang = sess.get("lang") or turn.profile.get("lang") or self.settings.default_lang
            turn.wlang = "hi" if turn.lang == "hi" else "en"
            sess["silence"] = sess.get("silence", 0) + 1
            mode = sess.get("mode", "idle")
            waiting = mode in FLOW_MODES or bool(sess.get("offer"))
            if not waiting:
                sess["silence"] = 0
                turn.say(ph("no_speech", turn.wlang), kind="silence")
            elif sess["silence"] < self.settings.same_turn_silence_limit:
                self._run("dispatch", self._reask, turn)
                turn.reply = ph("still_there", turn.wlang) + " " + turn.reply
            else:
                sess["silence"] = 0
                if mode in ("onboard", "ptest"):
                    self.profile.pause(turn)
                else:
                    sess.pop(mode, None)
                    sess["mode"] = "idle"
                    sess.pop("offer", None)
                    turn.say(ph("wait_ok", turn.wlang), kind="silence")
            turn.log("brain", "silence", count=sess.get("silence", 0), mode=mode)
            return self._finish(turn)

    def reset(self, device_id: str):
        """Forget the running conversation but keep the profile."""
        with self._lock(device_id):
            self.store.save_session(device_id, {})

    def delete_profile(self, device_id: str):
        with self._lock(device_id):
            self.store.delete_profile(device_id)

    def get_profile(self, device_id: str) -> dict:
        return self.store.get_profile(device_id)

    def status(self) -> dict:
        return {"version": __version__, "llm": self.guard.name, "llm_last_error": self.guard.last_error,
                "retrieval": self.retriever.mode, "passages": len(self.passages), "flows": len(self.content.flows),
                "yoga": len(self.content.yoga), "prakriti_questions": self.ptest.n_questions,
                "kosha": len(self.kosha), "roga": len(self.roga), "sarvam": self.sarvam.available, "gemini": self.gemini.available, "gemini_model": self.settings.gemini_model if self.gemini.available else "",
                "gemini_roles": list(self.settings.gemini_roles) if self.gemini.available else [], "history": self.store.keep_history, **self.store.stats()}

    # ------------------------------------------------------------------ turn plumbing
    def _lock(self, device_id: str):
        with self._locks_guard:
            return self._locks[device_id]

    def _new_turn(self, device_id, text, lang_hint, now) -> Turn:
        profile = self.store.get_profile(device_id)
        session = self.store.get_session(device_id)
        turn = Turn(device_id=device_id, raw=text or "", lang_hint=lang_hint, now=now or local_now(self.settings),
                    profile=profile, session=session)
        turn.meta["profile0"] = json.dumps(profile, sort_keys=True, ensure_ascii=False)
        turn.interp = self._interpret
        return turn

    def _interpret(self, turn: Turn):
        """Gemini reads a short reply that the rules could not take for yes/no, but only while we are waiting for such a reply."""
        sess = turn.session
        waiting = sess.get("mode", "idle") in FLOW_MODES or bool(sess.get("offer"))
        # while the person is giving their name, age or place those words ARE the personal data: nothing leaves the server then
        if sess.get("mode") == "onboard" or (sess.get("offer") or {}).get("kind") == "onboard":
            return None
        if not waiting or not self.enhancer.active("understand") or not sess.get("last_bot"):
            return None
        return self.enhancer.answer_kind(turn, sess["last_bot"])

    def _expire(self, turn: Turn):
        sess = turn.session
        last = sess.get("last_ts")
        if last is None:
            return
        idle = turn.ts - last
        if idle > OFFER_STALE_S:
            sess.pop("offer", None)
        if idle > FLOW_STALE_S:
            mode = sess.get("mode", "idle")
            if mode in ("onboard", "ptest") and sess.get(mode):
                sess["paused"] = {"mode": mode, "state": sess.pop(mode)}
            elif mode in ("symptom", "yoga"):
                sess.pop(mode, None)
            sess["mode"] = "idle"
            turn.log("brain", "expired_flow", mode=mode, idle_s=int(idle))

    def _run(self, name: str, fn, turn: Turn):
        try:
            fn(turn)
        except Exception as e:  # noqa: BLE001 - one broken agent must not take the device down
            import traceback
            traceback.print_exc()
            turn.log(name, "error", error=f"{type(e).__name__}: {e}")
            if name == "language" and turn.reply:
                turn.out_lang = turn.wlang
                return
            if name == "language" and not turn.wtext:
                turn.text = turn.text or (turn.raw or "").strip()
                turn.wtext = turn.text
                turn.lang = turn.lang or "hi"
                turn.wlang = "hi" if turn.lang == "hi" else "en"
                return
            self._reset_flows(turn)
            turn.say(ph("error", turn.wlang), kind="error")

    @staticmethod
    def _reset_flows(turn: Turn):
        for k in ("mode", "symptom", "yoga", "onboard", "ptest", "offer"):
            turn.session.pop(k, None)
        turn.session["mode"] = "idle"

    def _finish(self, turn: Turn) -> Reply:
        if not turn.reply:
            turn.say(ph("error", turn.wlang), kind="error")
        self._run("safety", self.safety.check, turn)
        self._run("language", self.language.outbound, turn)
        self._run("safety", self.safety.append, turn)
        sess, prof = turn.session, turn.profile
        sess["last_ts"] = turn.ts
        sess["last_bot"] = (turn.reply or "")[:300]          # what we just asked, for reading a hard-to-parse answer
        if turn.next == "listen" and not sess.get("offer") and sess.get("mode", "idle") == "idle":
            turn.next = "idle"                    # nothing is waiting for an answer
        if not turn.meta.get("wiped"):
            if json.dumps(prof, sort_keys=True, ensure_ascii=False) != turn.meta.get("profile0"):
                self.store.save_profile(turn.device_id, prof)
            self.store.save_session(turn.device_id, sess)
        self.store.log_turn(turn.device_id, turn.text, turn.reply, turn.kind, turn.out_lang, turn.trace)
        return Reply(text=turn.reply, lang=turn.out_lang, next=turn.next, kind=turn.kind, mode=sess.get("mode", "idle"),
                     name=prof.get("name", ""), citations=turn.citations, trace=turn.trace, user_lang=turn.lang,
                     user_text=turn.text)

    # ------------------------------------------------------------------ routing
    def _dispatch(self, turn: Turn):
        sess = turn.session
        mode = sess.get("mode", "idle")
        if mode in FLOW_MODES and not sess.get(mode):
            sess["mode"], mode = "idle", "idle"            # state lost: start clean
        if mode in FLOW_MODES:
            # During onboarding, a message that cannot be the answer to what we just asked is a question, and a
            # questionnaire must never swallow one. See ProfileAgent.can_be_the_answer.
            may = mode == "onboard" and not self.profile.can_be_the_answer(turn)
            new = self.router.interrupt(turn, onboard_may_interrupt=may)
            if new:
                turn.log("router", "interrupt", from_mode=mode, **new)
                if may:
                    # Onboarding is not abandoned for a question: it is answered, then the introduction carries on
                    # from where it was.
                    self._route(turn, new)
                    return self.profile.onboarding_reask(turn)
                self._leave_flow(turn, mode)
                return self._route(turn, new)
            self._continue_flow(turn, mode)
            if mode in ("onboard", "ptest") and sess.get("held") and sess.get("mode", "idle") == "idle" and not sess.get("offer"):
                self._answer_held(turn)             # the introduction and the test are over (or paused): now their question
            return
        offer = sess.pop("offer", None)
        if offer:
            yn = turn.yesno()
            if yn == "repeat":
                return self.profile.ask_offer(turn, offer) if offer["kind"] != "yoga" else self._ask_yoga_offer(turn, offer)
            if yn in ("yes", "no", "skip", "stop"):
                turn.log("router", "offer", kind=offer["kind"], answer=yn)
                return self._on_offer(turn, offer, "yes" if yn == "yes" else "no")
            turn.log("router", "offer_dropped", kind=offer["kind"])
        decision = self.router.classify(turn)
        turn.log("router", "route", **decision)
        if decision["intent"] in self.GATED and self.profile.needs_intake(turn):
            return self.profile.intake_start(turn)
        self._route(turn, decision)

    # what a stranger asks that must wait until we know who they are; greetings, thanks and commands never wait
    GATED = ("knowledge", "symptom", "yoga", "no_verse", "unknown")

    def _answer_held(self, turn: Turn):
        """The question the person asked before the introduction and the prakriti test, answered now, after their result."""
        sess = turn.session
        held = sess.pop("held", None)
        if not held:
            return
        lead, lead_kind = turn.reply, turn.kind
        turn.text, turn.wtext = held.get("text", ""), held.get("wtext", "")
        turn.done, turn.reply, turn.kind, turn.next, turn.native = False, "", "", "idle", False
        decision = self.router.classify(turn)
        turn.log("router", "held_question", **decision)
        self._route(turn, decision)
        if lead and turn.reply:
            turn.reply = f"{lead.rstrip()} {ph('intake_now_answer', turn.wlang)} {turn.reply}"
        elif lead:
            turn.reply = lead

    def _answer_each(self, turn: Turn, parts):
        """Two questions in one message get two answers, one after the other, each with its own sources."""
        asked, replies, kinds = turn.wtext, [], []
        for i, part in enumerate(parts):
            turn.wtext = part
            turn.done = False
            turn.reply = ""
            self.knowledge.answer(turn)
            if turn.reply:
                replies.append(turn.reply.strip())
                kinds.append(turn.kind)
            turn.log("knowledge", "part", n=i + 1, question=part[:60], kind=turn.kind)
        turn.wtext = asked
        if not replies:
            return
        replies, kinds = self._merge_parts(replies, kinds, turn.wlang)
        best = "answer" if "answer" in kinds else kinds[0]
        turn.say(" ".join(replies), kind=best)

    @staticmethod
    def _merge_parts(replies, kinds, wl):
        """Two answers become one. Each part carries its own framing sentence and, when it knows nothing, the whole
        "I am not sure, ask your Vaidya" line; repeated under one answer they read as a stutter."""
        dunno = ph("dont_know", wl)
        keep_r, keep_k, seen = [], [], set()
        answered = any(k in ("answer", "answer_weak") for k in kinds)
        for text, kind in zip(replies, kinds):
            if text in seen:
                continue
            if answered and dunno in text:
                text = text.replace(dunno, "").strip()
                if not text:
                    continue
            if keep_r:
                for pre in (ph("weak_prefix", wl), ph("general_prefix", wl)):
                    if text.startswith(pre):
                        text = text[len(pre):].lstrip()
            seen.add(text)
            keep_r.append(text)
            keep_k.append(kind)
        return (keep_r or replies[:1]), (keep_k or kinds[:1])

    def _leave_flow(self, turn: Turn, mode: str):
        """A new question never cancels what we were doing: the half-finished check is kept so that "जारी रखो" can
        pick it up again (the person is told so once, by _route)."""
        state = turn.session.pop(mode, None)
        if state:
            turn.session["paused"] = {"mode": mode, "state": state}
        turn.session["mode"] = "idle"
        turn.meta["left_flow"] = mode

    def _continue_flow(self, turn: Turn, mode: str):
        if mode == "ptest" and self.router.asks_progress(turn):
            return self.profile.ptest_progress(turn)
        {"onboard": self.profile.onboarding_step, "ptest": self.profile.ptest_step,
         "symptom": self.symptom.step, "yoga": self.yoga.step}[mode](turn)

    def _on_offer(self, turn: Turn, offer: dict, yn: str):
        if offer["kind"] == "yoga":
            return self.yoga.on_offer(turn, offer, yn)
        return self.profile.on_offer(turn, offer, yn)

    def _ask_yoga_offer(self, turn: Turn, offer: dict):
        turn.session["offer"] = offer
        turn.say(ph(offer.get("ask", "sx_offer_yoga"), turn.wlang), kind="repeat", next="listen")

    def _reask(self, turn: Turn):
        sess = turn.session
        mode = sess.get("mode", "idle")
        if mode == "onboard":
            return self.profile.onboarding_ask(turn)
        if mode == "ptest":
            return self.profile.ptest_ask(turn)
        if mode == "symptom":
            return self.symptom.reask(turn)
        if mode == "yoga":
            return self.yoga.reask(turn)
        offer = sess.get("offer")
        if offer and offer["kind"] == "yoga":
            return self._ask_yoga_offer(turn, offer)
        if offer:
            return self.profile.ask_offer(turn, offer)
        turn.say(ph("no_speech", turn.wlang), kind="silence")

    def _route(self, turn: Turn, d: dict):
        intent, wl = d["intent"], turn.wlang
        if intent == "greeting":
            return self.profile.greet(turn)
        if intent == "thanks":
            return turn.say(ph("thanks", wl), kind="smalltalk")
        if intent == "howareyou":
            return turn.say(ph("howareyou", wl), kind="smalltalk")
        if intent == "no_verse":
            # Six Charaka chapters are held in full (see brain/roga.py), so for those diseases "श्लोक दिखाओ" is a
            # question that can now be answered honestly instead of refused.
            roga = self.roga_agent.look_up(turn)
            if roga and self.roga_agent.give_verses(turn, roga):
                return
            found = self.kosha_agent.verse_for(turn)      # we may actually hold this one
            if found:
                return self.kosha_agent.give_verse(turn, found)
            return turn.say(ph("no_verse", wl), kind="refusal_scope", next="listen")
        if intent == "research":
            return turn.say(ph("no_research", wl), kind="refusal_scope")
        if intent == "hearing":
            return turn.say(ph("hearing", wl), kind="smalltalk", next="listen")
        if intent == "introduce":
            name = extract_name_statement(turn.text)
            if name:
                turn.profile["name"] = name
            turn.say(ph("help", wl), kind="help", address=bool(name))
            return self.profile.offer_onboarding(turn)
        if intent == "bye":
            return turn.say(ph("bye", wl), kind="smalltalk")
        if intent == "help":
            turn.say(ph("help", wl), kind="help")
            return self.profile.offer_onboarding(turn)
        if intent == "identity":
            turn.say(ph("identity", wl), kind="help")
            return self.profile.offer_onboarding(turn)
        if intent == "delete":
            return self.profile.delete_ask(turn)
        if intent == "setup":
            return self.profile.onboarding_start(turn)
        if intent == "ptest_start":
            return self.profile.ptest_start(turn)
        if intent == "ptest_resume":
            return self.profile.resume(turn)
        if intent == "prakriti_query":
            return self.profile.prakriti_query(turn)
        if intent == "name_query":
            return self.profile.name_query(turn)
        if intent == "yoga":
            return self.yoga.handle(turn, d.get("flow"))
        if intent == "symptom":
            return self.symptom.start(turn, d["flow"])
        if intent == "bare_answer":
            return turn.say(ph("how_help", wl), kind="smalltalk", next="listen")
        if intent == "offtopic":
            if d.get("why") == "weather":
                ritu = ritu_for(turn.now.date())
                return turn.say(ph("weather_now", wl, ritu=ritu[wl if wl in ("hi", "en") else "en"]), kind="refusal_scope")
            return turn.say(ph("out_of_scope", wl), kind="refusal_scope")
        parts = split_questions(turn.wtext or turn.text) if not d.get("flow") else [turn.wtext or turn.text]
        if len(parts) > 1:
            self._answer_each(turn, parts)
        else:
            self.knowledge.answer(turn, d.get("flow"))
        if turn.meta.get("left_flow") in ("symptom", "ptest") and turn.reply and not turn.native:
            turn.reply = turn.reply.rstrip() + " " + ph("flow_paused", wl)       # nothing is lost, and they choose when
            return
        if turn.kind in ("answer", "answer_weak", "answer_general"):
            self.profile.offer_onboarding(turn)
