"""
Yoga agent: one practice at a time, chosen for the problem the person mentioned (or the one we just talked about)
and for their prakriti. Pregnancy limits the choice to gentle breathing, walking and relaxation.
"""
from ..phrases import ph
from .base import Agent, Turn
from .safety_agent import risk_flags

_GENERAL = ["belly_breathing", "tadasana", "walking"]
_GENTLE = {"belly_breathing", "nadi_shodhana", "bhramari", "shavasana", "walking"}   # allowed in pregnancy
MAX_PRACTICES = 3


class YogaAgent(Agent):
    name = "yoga"

    # ------------------------------------------------------------------ choosing
    def pick(self, turn: Turn, issues):
        parts = set(self.content.prakriti_parts(turn.profile.get("prakriti", "")))
        flags = risk_flags(turn)
        scored = []
        for i, (yid, y) in enumerate(self.content.yoga.items()):
            score = 0
            if issues and any(f in y.get("good_for", []) for f in issues):
                score += 3
            score += len(parts & set(y.get("doshas", [])))
            if score:
                scored.append((-score, i, yid))
        scored.sort()
        ids = [yid for _, _, yid in scored if issues and any(f in self.content.yoga[yid].get("good_for", []) for f in issues)]
        if not ids:
            ids = [yid for yid in _GENERAL if yid in self.content.yoga] if not parts else [yid for _, _, yid in scored]
            ids = ids or [yid for yid in _GENERAL if yid in self.content.yoga]
        if "pregnancy" in flags:
            ids = [y for y in ids if y in _GENTLE] or ["belly_breathing"]
        return ids[:MAX_PRACTICES]

    # ------------------------------------------------------------------ talking
    def handle(self, turn: Turn, flow_id=None):
        router = self.svc.router
        issues = []
        if flow_id:
            issues.append(flow_id)
        for fid, n, strong in router.flow_hits(f"{turn.text} {turn.wtext}")[:2]:
            if fid not in issues:
                issues.append(fid)
        ids = self.pick(turn, issues)
        turn.log(self.name, "pick", issues=issues, practices=ids)
        self.start_queue(turn, ids)

    def start_queue(self, turn: Turn, ids):
        ids = [y for y in ids if y in self.content.yoga][:MAX_PRACTICES]
        if not ids:
            ids = ["belly_breathing"]
        turn.session["yoga"] = {"queue": ids, "pos": 0, "unclear": 0}
        turn.session["mode"] = "yoga"
        turn.session.pop("offer", None)
        self._present(turn)

    def _present(self, turn: Turn):
        st = turn.session["yoga"]
        wl = turn.wlang
        y = self.content.yoga[st["queue"][st["pos"]]]
        more = st["pos"] + 1 < len(st["queue"])
        parts = [ph("yg_intro", wl), y["name"][wl] + "।" if wl == "hi" else y["name"]["en"] + ".",
                 ph("yg_time", wl) + " " + y["time"][wl] + ("।" if wl == "hi" else "."), " ".join(y["steps"][wl][:5]),
                 ph("yg_benefit", wl) + " " + y["benefit"][wl]]
        care = y.get("avoid_if", {}).get(wl) or []
        if care:
            parts.append(ph("yg_care", wl) + " " + care[0])
        if more:
            parts.append(ph("yg_next", wl))
        else:
            turn.session.pop("yoga", None)
            turn.session["mode"] = "idle"
        turn.citations.append({"id": f"yoga-{y['id']}", "work": y.get("work", "Traditional yoga practice"), "locator": y["name"]["en"],
                               "kind": "yoga", "license": y.get("license", ""), "verified": bool(y.get("verified")), "url": ""})
        turn.say(" ".join(parts), kind="yoga", next="listen" if more else "idle")

    def step(self, turn: Turn):
        st = turn.session["yoga"]
        wl = turn.wlang
        yn = turn.yesno()
        if yn == "yes":
            st["pos"] += 1
            st["unclear"] = 0
            if st["pos"] < len(st["queue"]):
                return self._present(turn)
        elif yn == "repeat":
            return self._present(turn)
        elif yn not in ("no", "stop", "skip"):
            st["unclear"] += 1
            if st["unclear"] < 2:
                return turn.say(ph("unclear_yesno", wl) + " " + ph("yg_next", wl), kind="yoga", next="listen")
        turn.session.pop("yoga", None)
        turn.session["mode"] = "idle"
        turn.say(ph("yg_done", wl), kind="yoga")

    def reask(self, turn: Turn):
        turn.say(ph("yg_next", turn.wlang), kind="repeat", next="listen")

    def on_offer(self, turn: Turn, offer: dict, yn: str):
        if yn == "yes":
            return self.start_queue(turn, offer.get("ids", []))
        turn.say(ph("ok_care", turn.wlang), kind="yoga")
