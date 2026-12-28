"""Sends the AI back when it ends its turn by announcing work it could do now. Reads English and Turkish."""
import re

WHEN = ["stop"]

ANNOUNCES = re.compile(
    r"\b(?:next|now),?\s+(?:i(?:'|’)?(?:ll|m| will| am)|let me)\b[^.!?\n]{0,80}"
    r"|\bi(?:'|’)?(?:ll| will)\s+(?:now|next)\b[^.!?\n]{0,80}"
    r"|\bi(?:'|’)?m\s+(?:now\s+)?(?:continuing|starting|moving on)\b[^.!?\n]{0,80}"
    r"|\b(?:next up|the next step|up next)\b[^.!?\n]{0,80}"
    r"|\b(?:şimdi|ardından)\b[^.!?\n]{0,160}?(?:[ıiuü]yorum|[ae]ca[ğg][ıi]m|[ae]ce[ğg]im)\b"
    r"|\b(?<!ilk )sırada(?:ki iş)?\b[^.!?\n]{0,140}\b(?:var|yapmak|yazmak|düzeltmek|eklemek)\b", re.I)

# Asking for a mere "go on" is the same mistake.
ASKS_FOR_GO = re.compile(
    r"\b(?:say|write|type|reply(?: with)?)\s+[\"“«'](?:go on|continue|go ahead|next)[\"”»'][^.!?\n]{0,60}"
    r"|[\"“«']devam(?: et)?[\"”»']\s*(?:yaz|de)\w*[^.!?\n]{0,60}", re.I)

# The AI is right to stop when something or someone else has to move first.
WAITS = re.compile(
    r"\b(?:when|once|after|until|as soon as|if|unless)\b|\b(?:from now on|this time|waiting|background|scheduled|running|your turn)\b"
    r"|\b\w+(?:[ıiuü]nc[ae]|[aeıiuü]rs[ae]n?|dan sonra|den sonra|tan sonra|ten sonra)\b|\b(?:arka planda|bekl\w+|sürüyor|kontrollerde|yeniden çekiliyor)\b", re.I)
# A usage limit, a fresh chat, an update, a later day or an order to stop are good reasons, also for asking.
STOPS = re.compile(r"\blimit\w*|/clear|/compact|\bupdate|\brestart|güncelle|\bpaused?\b|\bstopped\b|duraklat|durdu\w*|\bmola|bilgisayar|\btomorrow|\byarın|söylemiştin|yeni oturum|new session"
    r"|\b\d\d?[:.]\d\d\b|\b\d+[.' ]?(?:ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık|minutes?|dakika)"
    r"|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w* \d", re.I)


def ending(text):
    text = re.sub(r"```.*?```", " ", text, flags=re.S).strip()
    parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    return parts[-1][-500:] if parts else ""


def check(e):
    end = ending(e.text)
    if e.busy or "?" in end or STOPS.search(end):
        return None
    found = ASKS_FOR_GO.search(end) or (not WAITS.search(end) and ANNOUNCES.search(end))
    if not found:
        return None
    return ("You ended your turn with work still to do: «%s». Do it now, in this turn, and report when it is done. "
            "Stop only for something the user has to decide or do, and then name it in one line." % found.group(0).strip()[:160])
