"""Turn bare reader output into a complete sentence."""


def format_answer(answer: str) -> str:
    text = " ".join(str(answer).split()).strip()
    if not text:
        return "No answer was produced."
    if " " in text and text[-1] in ".!?":
        return text
    return f"The answer is {text.rstrip('.')}."
