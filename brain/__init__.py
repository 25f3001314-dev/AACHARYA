"""
Aacharya brain: a small multi-agent system built around AyurParam.

    voice/text -> Language agent -> Safety agent -> Orchestrator -> (Profile | Symptom | Knowledge agents)
               -> Language agent -> voice

Every agent is plain Python with one job. The language model (AyurParam) is only asked to write the
final sentences from retrieved sources; it never decides about emergencies, doses or the onboarding flow.
"""
__version__ = "2.0.0"
