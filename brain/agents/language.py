"""
Language agent: finds out which language the person is using, brings their words into the working language
(Hindi or English) and brings the answer back into their language.

  Hindi and English are handled directly. Tamil and Telugu go through English with Sarvam translate.
  Names are never machine-translated: the name is added in front of the translated sentence.
  The safety messages already exist in all four languages, so they are not translated.
"""
import re

from ..phrases import ph
from ..spelling import repair as repair_spelling
from ..textutil import LANGS, clean_user_text, detect_lang, words
from .base import FLOW_MODES, Agent, Turn

_VOCATIVE = re.compile(
    r"^\s*(?:(?:hey|hi|hello|ok|okay|हे|ए|ऐ|अरे|ओ)\s+)?(?:आचार्य|आचार्या|aacharya|acharya|aachary|aacharyaa)(?=[\s,।.!:?-]|$)[\s,।.!:?-]*",
    re.IGNORECASE)
_NATIVE = re.compile(r"[ऀ-ॿ஀-௿ఀ-౿]")


class LanguageAgent(Agent):
    name = "language"

    # ------------------------------------------------------------------ in
    def inbound(self, turn: Turn):
        text = clean_user_text(turn.raw)
        stripped = _VOCATIVE.sub("", text).strip()
        turn.meta["called_by_name"] = stripped != text
        turn.text = stripped
        sess = turn.session
        mid_flow = sess.get("mode", "idle") in FLOW_MODES or bool(sess.get("offer"))
        fallback = sess.get("lang") or turn.profile.get("lang") or self.settings.default_lang
        lang = self._decide(turn.text, turn.lang_hint, fallback, mid_flow)
        turn.lang = lang
        turn.wlang = "hi" if lang == "hi" else "en"
        turn.wtext = turn.text
        if lang in ("hi", "en"):
            # typed Hinglish ("aswganda", "ayuved") is repaired for routing and retrieval only; turn.text stays as typed
            turn.wtext = repair_spelling(turn.text, self._trigger_words())
        failed = False
        if lang in ("ta", "te") and turn.text:
            en = self.svc.sarvam.translate(turn.text, lang, "en")
            failed = en == turn.text
            turn.wtext = en
        sess["lang"] = lang
        turn.log(self.name, "in", lang=lang, wlang=turn.wlang, translated=(lang in ("ta", "te") and not failed),
                 hint=turn.lang_hint or "")

    def _trigger_words(self):
        if not hasattr(self, "_trigger_cache"):
            self._trigger_cache = tuple(sorted({t.lower() for f in self.content.flows.values() for t in f.get("triggers", [])
                                                if t.isascii() and " " not in t and len(t) >= 4}))
        return self._trigger_cache

    def _decide(self, text: str, hint, fallback: str, mid_flow: bool) -> str:
        if not text:
            return fallback if fallback in LANGS else "hi"
        d = detect_lang(text, default=fallback)
        native_script = bool(_NATIVE.search(text))
        if hint in LANGS and not native_script:
            # Latin letters: the speech recogniser knows better than a word list, except that Hindi spoken
            # to the recogniser may come back romanised, which is still Hindi
            lang = hint if hint in ("hi", "en") else d
            if hint == "en" and d == "hi":
                lang = "hi"
        else:
            lang = d
        if mid_flow and len(words(text)) <= 3 and not native_script and fallback in LANGS:
            return fallback                       # "yes", "ok", "haan" must not flip the language of a running flow
        return lang if lang in LANGS else "hi"

    # ------------------------------------------------------------------ out
    def outbound(self, turn: Turn):
        reply = turn.reply
        if turn.native:
            turn.out_lang = turn.lang
        elif turn.lang in ("ta", "te"):
            tr = self.svc.sarvam.translate(reply, "en", turn.lang)
            if tr and tr != reply:
                reply, turn.out_lang = tr, turn.lang
            else:
                turn.out_lang = "en"              # cannot translate: English is the language most people can read
        else:
            turn.out_lang = turn.wlang
        name = (turn.profile.get("name") or "").strip()
        if turn.address and name:
            reply = (f"{name} जी, " if turn.out_lang == "hi" else f"{name}, ") + reply
        turn.reply = reply
        turn.log(self.name, "out", lang=turn.out_lang)

    # ------------------------------------------------------------------ fixed sentences in the person's language
    def phrase(self, key: str, turn: Turn, **kw) -> str:
        """A fixed sentence in the final language (Tamil/Telugu through translation, cached)."""
        if turn.out_lang in ("hi", "en"):
            return ph(key, turn.out_lang, **kw)
        en = ph(key, "en", **kw)
        tr = self.svc.sarvam.translate(en, "en", turn.out_lang)
        return tr or en
