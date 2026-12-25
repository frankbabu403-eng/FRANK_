"""FRANK bot UI: har card/message table-border me, text small caps font me.

Ek hi jagah se sab badalta hai — Message.reply_text / edit_text,
Bot.send_message, CallbackQuery.edit_message_text aur saare button.
Code block, URL, @username, /command aur ENV_KEY jaise naam nahi badalte,
taaki copy-paste aur command kaam karte rahen.
"""
import html
import re

_SC = {
    "a": "ᴀ", "b": "ʙ", "c": "ᴄ", "d": "ᴅ", "e": "ᴇ", "f": "ꜰ", "g": "ɢ",
    "h": "ʜ", "i": "ɪ", "j": "ᴊ", "k": "ᴋ", "l": "ʟ", "m": "ᴍ", "n": "ɴ",
    "o": "ᴏ", "p": "ᴘ", "q": "ꞯ", "r": "ʀ", "s": "ꜱ", "t": "ᴛ", "u": "ᴜ",
    "v": "ᴠ", "w": "ᴡ", "x": "x", "y": "ʏ", "z": "ᴢ",
}
# In tokens ko bilkul mat chhedo: URL, @username, /command, ENV_KEY,
# file naam (main.py), KEY=VALUE wala hissa.
_PROTECT = re.compile(
    r"(&(?:#\d+|[a-zA-Z]+);|https?://\S+|www\.\S+|@\w+|/[a-zA-Z_][\w]*"
    r"|\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b|\b[\w.-]+\.(?:py|zip|txt|sh|json|ya?ml)\b"
    r"|\b\w+=\S*)"
)
_TAG = re.compile(r"(<[^>]+>)")
BORDER_TOP = "┏━━━━━━━━━━━━━━━━━━━━┓"
BORDER_MID = "┣━━━━━━━━━━━━━━━━━━━━┫"
BORDER_BOT = "┗━━━━━━━━━━━━━━━━━━━━┛"


def small_caps(text):
    if not text:
        return text
    parts = _PROTECT.split(str(text))
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 1:  # protected token
            out.append(part)
        else:
            out.append("".join(_SC.get(c.lower(), c) if c.isalpha() and c.isascii() else c
                               for c in part))
    return "".join(out)


def _small_caps_html(text):
    """HTML text ke sirf text hisse small caps karo; tag aur code/pre chhodo."""
    out, skip = [], 0
    for part in _TAG.split(text):
        if part.startswith("<"):
            low = part.lower()
            if low.startswith(("<code", "<pre")):
                skip += 1
            elif low.startswith(("</code", "</pre")):
                skip = max(0, skip - 1)
            out.append(part)
        elif skip:
            out.append(part)
        else:
            out.append(small_caps(part))
    return "".join(out)


def card(text, parse_mode=None):
    """Message ko table-border card + small caps me badlo. (text, parse_mode) do."""
    if text is None:
        return text, parse_mode
    text = str(text)
    if text.startswith(BORDER_TOP) or "<pre>" in text:
        return text, parse_mode
    if str(parse_mode).upper() == "HTML":
        body = _small_caps_html(text)
    else:
        body = _small_caps_html(html.escape(text))
    lines = body.strip("\n").split("\n")
    rows = [BORDER_TOP]
    for i, line in enumerate(lines):
        if not line.strip():
            # khali line = table ki separator line (pehli/akhri par nahi)
            if 0 < i < len(lines) - 1 and rows[-1] != BORDER_MID:
                rows.append(BORDER_MID)
            continue
        rows.append("┃ " + line)
    rows.append(BORDER_BOT)
    result = "\n".join(rows)
    if len(result) > 4090:  # Telegram limit — tag tode bina plain text katao
        plain = html.unescape(_TAG.sub("", body))
        result = html.escape(plain[:4000]) + "\n…(kata hua)"
    return result, "HTML"


_installed = False


def install():
    global _installed
    if _installed:
        return
    _installed = True
    from telegram import Bot, CallbackQuery, InlineKeyboardButton, KeyboardButton, Message

    def wrap_text_method(cls, name, text_pos=0):
        orig = getattr(cls, name)

        async def wrapper(self, *args, **kwargs):
            args = list(args)
            if len(args) > text_pos and isinstance(args[text_pos], str):
                args[text_pos], kwargs["parse_mode"] = card(
                    args[text_pos], kwargs.get("parse_mode"))
            elif isinstance(kwargs.get("text"), str):
                kwargs["text"], kwargs["parse_mode"] = card(
                    kwargs["text"], kwargs.get("parse_mode"))
            return await orig(self, *args, **kwargs)

        setattr(cls, name, wrapper)

    wrap_text_method(Message, "reply_text")
    wrap_text_method(Message, "edit_text")
    wrap_text_method(CallbackQuery, "edit_message_text")
    wrap_text_method(Bot, "send_message", text_pos=1)  # (chat_id, text, ...)

    for cls in (InlineKeyboardButton, KeyboardButton):
        orig_init = cls.__init__

        def make_init(orig):
            def __init__(self, text, *args, **kwargs):
                orig(self, small_caps(text), *args, **kwargs)
            return __init__

        cls.__init__ = make_init(orig_init)
