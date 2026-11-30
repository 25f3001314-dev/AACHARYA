"""
The one prompt format, shared by training (training/make_train_jsonl.py, the Colab notebook) and serving
(brain/llm.py). Keeping them identical is what makes the fine-tune work at run time.

    user message = SYSTEM_PROMPT + blank line + "[context and sources] " + question
"""
from typing import List, Sequence

SYSTEM_PROMPT = (
    "तुम आचार्य हो, आयुर्वेद के सहायक। सिर्फ़ आयुर्वेद, दिनचर्या, ऋतुचर्या, आहार और योग पर संक्षेप में (3 वाक्य तक) जवाब दो, "
    "उसी भाषा में जिसमें सवाल पूछा गया है। अगर [ ] में स्रोत दिए हों तो जवाब उन्हीं पर आधारित रखो। दवा की मात्रा कभी मत बताओ। "
    "पक्का न पता हो तो साफ़ कहो कि नहीं पता। गंभीर लक्षण पर डॉक्टर या 112 की सलाह दो।"
)


def build_context(prakriti: str = "", ritu: str = "", desha: str = "", kaal: str = "", age=None, diet: str = "",
                  lang: str = "hi") -> str:
    """Short profile line. Same words in training data and at run time."""
    if lang == "hi":
        parts = []
        if prakriti:
            parts.append(f"प्रकृति: {prakriti}।")
        if ritu:
            parts.append(f"ऋतु: {ritu}।")
        if desha:
            parts.append(f"देश: {desha}।")
        if kaal:
            parts.append(f"काल: {kaal}।")
        if age:
            parts.append(f"आयु: {age}।")
        if diet:
            parts.append(f"आहार: {diet}।")
    else:
        parts = []
        if prakriti:
            parts.append(f"Prakriti: {prakriti}.")
        if ritu:
            parts.append(f"Season: {ritu}.")
        if desha:
            parts.append(f"Region type: {desha}.")
        if kaal:
            parts.append(f"Time: {kaal}.")
        if age:
            parts.append(f"Age: {age}.")
        if diet:
            parts.append(f"Diet: {diet}.")
    return " ".join(parts)


def build_sources(sources: Sequence[str]) -> str:
    return "स्रोत: " + " ".join(f"({i}) {s}" for i, s in enumerate(sources, 1)) if sources else ""


def join_context(profile_ctx: str, sources: Sequence[str]) -> str:
    return " ".join(x for x in (profile_ctx, build_sources(sources)) if x)


def build_user_message(question: str, context: str = "") -> str:
    ctx = f"[{context}] " if context else ""
    return f"{SYSTEM_PROMPT}\n\n{ctx}{question}"


def source_budget(sources: List[str], max_chars: int = 420) -> List[str]:
    """Trim sources so the prompt stays short (the fine-tune was trained with at most a few hundred characters)."""
    out, used = [], 0
    for s in sources:
        s = s.strip()
        if used + len(s) > max_chars and out:
            break
        out.append(s[:max_chars])
        used += len(s)
    return out
