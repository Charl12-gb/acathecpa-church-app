"""
Nettoyage de ce que renvoie Claude avant de le renvoyer au navigateur.

HTML : uniquement p, h2, h3, h4, ul, ol, li, strong, em, blockquote, br, sans
aucun attribut (pas de lien, pas d'image, pas de style). Les autres balises
disparaissent mais leur texte reste ; script, style et assimilés disparaissent
avec leur contenu.
"""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser

ALLOWED_TAGS = {"p", "h2", "h3", "h4", "ul", "ol", "li", "strong", "em", "blockquote", "br"}
VOID_TAGS = {"br"}
# Équivalents courants ramenés à la liste autorisée.
TAG_ALIASES = {"b": "strong", "i": "em", "h1": "h2", "h5": "h4", "h6": "h4"}
# Balises supprimées avec tout leur contenu.
DROPPED_WITH_CONTENT = {
    "script", "style", "iframe", "object", "embed", "noscript", "template", "svg", "math",
    "head", "title", "textarea", "select", "button", "form",
}

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class _Cleaner(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.open: list[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        tag = TAG_ALIASES.get(tag.lower(), tag.lower())
        if tag in DROPPED_WITH_CONTENT:
            self.skip_depth += 1
            return
        if self.skip_depth or tag not in ALLOWED_TAGS:
            return
        if tag in VOID_TAGS:
            self.out.append(f"<{tag}>")
            return
        self.out.append(f"<{tag}>")
        self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        tag = TAG_ALIASES.get(tag.lower(), tag.lower())
        if not self.skip_depth and tag in VOID_TAGS:
            self.out.append(f"<{tag}>")

    def handle_endtag(self, tag):
        tag = TAG_ALIASES.get(tag.lower(), tag.lower())
        if tag in DROPPED_WITH_CONTENT:
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if self.skip_depth or tag not in ALLOWED_TAGS or tag in VOID_TAGS:
            return
        if tag in self.open:
            # Ferme aussi les balises restées ouvertes à l'intérieur.
            while self.open:
                current = self.open.pop()
                self.out.append(f"</{current}>")
                if current == tag:
                    break

    def handle_data(self, data):
        if not self.skip_depth:
            self.out.append(html.escape(data, quote=False))

    def result(self) -> str:
        while self.open:
            self.out.append(f"</{self.open.pop()}>")
        return "".join(self.out)


def clean_html(value) -> str:
    if not isinstance(value, str):
        return ""
    cleaner = _Cleaner()
    cleaner.feed(_CONTROL_CHARS.sub("", value))
    cleaner.close()
    text = cleaner.result()
    # Paragraphs vides laissés par des balises retirées.
    text = re.sub(r"<p>\s*</p>", "", text)
    return text.strip()


def html_has_text(value: str) -> bool:
    return bool(re.sub(r"<[^>]*>", "", value or "").strip())


def html_to_text(value) -> str:
    """Texte brut d'un HTML (contenu des leçons envoyé à Claude)."""
    if not isinstance(value, str):
        return ""
    text = re.sub(r"(?i)<\s*(br|/p|/h[1-6]|/li|/blockquote)\s*/?>", "\n", value)
    text = re.sub(r"<[^>]*>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def clean_text(value, max_length: int | None = None, *, multiline: bool = False) -> str:
    """Texte simple : sans balise, sans < ni > (règle des titres de la plateforme)."""
    if not isinstance(value, str):
        return ""
    text = _CONTROL_CHARS.sub("", value)
    text = re.sub(r"<[^>]*>", "", text)
    text = text.replace("<", "").replace(">", "")
    if multiline:
        text = "\n".join(line.strip() for line in text.splitlines())
        text = re.sub(r"\n{3,}", "\n\n", text)
    else:
        text = re.sub(r"\s+", " ", text)
    text = text.strip()
    if max_length is not None and len(text) > max_length:
        # Coupé au dernier mot entier quand c'est possible.
        cut = text[:max_length]
        space = cut.rfind(" ")
        if space > max_length // 2:
            cut = cut[:space]
        text = cut.rstrip(" ,;:-—")
    return text


def clean_list(values, *, max_items: int = 20, max_length: int = 300) -> list[str]:
    if not isinstance(values, list):
        return []
    items = [clean_text(v, max_length) for v in values]
    return [item for item in items if item][:max_items]
