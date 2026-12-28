"""Sends the AI back when it hands the user a list of clicks that it could do itself. Reads English and Turkish."""
import re

WHEN = ["stop"]

STEP = re.compile(
    r"^\s*\d+[.)]\s+(?:[^\n]{0,60}?\b(?:open|click|press|go to|select|choose|right[- ]click|run|paste|install)\b"
    r"|[^\n]{3,140}\b(?:aç|tıkla|bas|gir|seç|yapıştır|kur|çalıştır|kapat)\b\**[.!]?\s*$)", re.I | re.M)
ONLY_THE_USER = re.compile(
    r"password|passkey|sign[- ]?in|signed in|log ?in|two[- ]factor|2fa|payment|\bpay\b|\btrust\b|permission|\buac\b|administrator|phone|settings\.json|"
    r"i can(?:['’]t|not)|şifre|parola|giriş yap|oturum aç|ödeme|izin|yönetici|telefon|yapamam|yapamıyorum", re.I)
ASKED = re.compile(r"\b(?:how (?:do|can|to|would)|tell me how|steps?|nasıl|adım\w*)\b", re.I)


def check(e):
    text = re.sub(r"```.*?```", " ", e.text, flags=re.S)
    if e.busy or len(STEP.findall(text)) < 2 or ONLY_THE_USER.search(text) or ASKED.search(e.turn.prompt):
        return None
    return ("You gave the user steps to do by hand. Do every step that your tools can do and that you are allowed to do, and leave only what the user "
            "alone can do, with the reason in a few words.")
