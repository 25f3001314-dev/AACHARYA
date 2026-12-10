"""
The disease agent — the one that answers "why".

Aacharya's corpus answers a complaint, the Kosha answers a concept, and this agent answers an illness: it takes the
disease the person named and reports what Charaka says about it in Charaka's own order — कारण, पूर्वरूप, लक्षण,
चिकित्सा सूत्र, पथ्य, अपथ्य — plus modern warning signs written here.

It runs under the same rules as every other agent. Safety decisions are made before any agent runs, so an emergency
or a dose question never reaches this one. It gives no dose, names no formulation, and claims no cure. Every answer
says which chapter it rests on and that the translation behind it has not been checked against print.

The one thing it adds to other agents' answers is the `why_line`: a single sentence explaining why the advice is what
it is. That is what a person with a years-long illness is really asking, and it is the difference between being told
to walk and understanding that Charaka's first listed cause of prameha was sitting still.
"""
from typing import List, Optional, Tuple

from ..phrases import ph
from ..safety import has_nonveg
from ..roga import Roga, RogaBook, aspect_label
from .base import Agent, Turn

# How many fields a "tell me about this disease" answer speaks. The keychain reads answers aloud, so a whole chapter
# is not an answer; cause, signs and direction are, and the rest is offered.
WHOLE_FIELDS = ("nidana", "rupa", "sutra")


class RogaAgent(Agent):
    name = "roga"

    @property
    def book(self) -> Optional[RogaBook]:
        return self.svc.roga

    @property
    def source(self):
        return self.svc.roga_source

    def available(self) -> bool:
        return bool(self.book and len(self.book))

    # ------------------------------------------------------------------ recognition
    def look_up(self, turn: Turn, named_only: bool = False) -> Optional[Roga]:
        """The disease this turn is about, if any. Both the person's own words and the working language are checked,
        because somebody may type "sugar" and have it translated before the agents see it.

        With `named_only`, only the illness called by its name counts — see RogaBook.find."""
        if not self.available():
            return None
        for text in (turn.text, turn.wtext):
            if not text:
                continue
            found = self.book.find(text, named_only=named_only)
            if found:
                turn.log(self.name, "match", roga=found.id, named_only=named_only)
                return found
        return None

    def aspect_asked(self, turn: Turn) -> Optional[str]:
        for text in (turn.text, turn.wtext):
            got = RogaBook.aspect_of(text or "")
            if got:
                return got
        return None

    # ------------------------------------------------------------------ what the person hears
    def answer_for(self, turn: Turn, roga: Roga, aspect: Optional[str] = None) -> str:
        """The disease-level answer, in the person's working language, with the chapter named."""
        wl = turn.wlang
        aspect = aspect or self.aspect_asked(turn)
        parts: List[str] = []
        more = ""
        if aspect:
            a = roga.aspect(aspect)
            if not a or not a.text(wl):
                return ""
            label = aspect_label(aspect, wl)
            parts.append(f"{roga.name(wl)} — {label}: {a.text(wl)}" if label else a.text(wl))
            turn.citations.append(roga.citation(aspect))
            used = [aspect]
        else:
            head = roga.modern(wl)
            if head:
                parts.append(head + ("।" if wl == "hi" and not head.endswith(("।", ".")) else ""))
            used = []
            for key in WHOLE_FIELDS:
                a = roga.aspect(key)
                if not a or not a.text(wl):
                    continue
                label = aspect_label(key, wl)
                parts.append(f"{label}: {a.text(wl)}" if label else a.text(wl))
                turn.citations.append(roga.citation(key))
                used.append(key)
            if not used:
                return ""
            more = ph("roga_more", wl)      # offered at the end, after the doctor line, not in the middle

        # A disease answer always carries its "when to see a doctor" field, whatever was asked, unless that was the
        # question itself. A person reading about their own long illness is the person who most needs that line.
        if "doctor" not in used:
            doc = roga.aspect("doctor")
            if doc and doc.text(wl):
                parts.append(f"{aspect_label('doctor', wl)}: {doc.text(wl)}")
                turn.citations.append(roga.citation("doctor"))

        # The chapter is named, and that is the useful part: a vaidya can check it, a person can look it up. The
        # longer "these words are mine and the translation is unchecked" note is not repeated under every answer —
        # a caveat a person hears ten times is a caveat they stop hearing. It stays where it earns its place: on
        # SOURCE.md, in the README, and spoken whenever an actual verse is read out.
        refs = ", ".join(roga.chapter_refs(wl))
        if refs:
            parts.append(ph("roga_source", wl).format(refs=refs))
        if more:
            parts.append(more)
        turn.log(self.name, "answer", roga=roga.id, aspect=aspect or "whole", fields=used)
        return " ".join(p for p in parts if p)

    def why_line(self, turn: Turn, roga: Roga) -> str:
        """One sentence: why the advice for this illness is what it is. Appended to another agent's answer, so it
        carries its own source and nothing else."""
        a = roga.aspect("why")
        wl = turn.wlang
        if not a or not a.text(wl):
            return ""
        turn.citations.append(roga.citation("why"))
        turn.log(self.name, "why", roga=roga.id)
        return a.text(wl)

    def device_line(self, turn: Turn, roga: Roga) -> str:
        """What the keychain itself can do about this illness. Ours, not Charaka's, and it promises only reminders."""
        return roga.device(turn.wlang)

    # ------------------------------------------------------------------ the verse behind a field
    def verses_for(self, turn: Turn, roga: Roga, aspect: str, limit: int = 2) -> List[Tuple[str, str]]:
        """The actual Charaka verses a field was written from, when we hold that chapter. English only: the
        translation is reported as the English it is, never passed off as Aacharya's Hindi."""
        a = roga.aspect(aspect)
        if not a or not self.source:
            return []
        got = self.source.verses_for(a, limit=limit)
        if got:
            turn.log(self.name, "verses", roga=roga.id, aspect=aspect, n=len(got))
        return got

    def give_verses(self, turn: Turn, roga: Roga, aspect: Optional[str] = None) -> bool:
        """Read out the verses behind a field. True when something was actually said."""
        wl = turn.wlang
        aspect = aspect or self.aspect_asked(turn) or "nidana"
        got = self.verses_for(turn, roga, aspect, limit=0)      # everything we hold, then narrowed below
        if turn.profile.get("diet") == "veg":
            # Charaka's own verses name meat juices freely. A person who told us they are vegetarian is not read
            # those, and a verse is dropped whole rather than having a line cut out of it.
            got = [(t, loc) for t, loc in got if not has_nonveg(t)]
        got = got[:2]
        if not got:
            return False
        parts = [ph("roga_verse_prefix", wl).format(name=roga.name(wl), label=aspect_label(aspect, wl))]
        for text, locator in got:
            parts.append(f"{locator}: {text}")
        parts.append(ph("roga_verse_note", wl))
        turn.citations.append(roga.citation(aspect))
        turn.say(" ".join(parts), kind="answer_roga_verse")
        return True
