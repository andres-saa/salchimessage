import unicodedata
from typing import Optional

def _is_letter(ch: str) -> bool:
    # True si es letra Unicode (categoría que empieza por 'L')
    return ch.isalpha()

def _first_letter(token: str) -> Optional[str]:
    for ch in token:
        if _is_letter(ch):
            return ch
    return None

def _strip_invisible(s: str) -> str:
    """Quita espacios y algunos caracteres no visibles/combining."""
    out = []
    for ch in s:
        cat = unicodedata.category(ch)
        if ch.isspace():
            continue
        if cat in ("Mn", "Me", "Cf"):  # marcas combinantes / formatos (incluye ZWJ)
            continue
        out.append(ch)
    return "".join(out)

def initials_from_name(name: Optional[str]) -> str:
    if not name:
        return "?"

    # Normaliza espacios
    clean = " ".join(name.strip().split())

    # Separa por espacios
    tokens = clean.split(" ")

    # Filtra tokens que contengan al menos una letra
    letter_tokens = [t for t in tokens if any(_is_letter(c) for c in t)]

    if len(letter_tokens) >= 2:
        a = _first_letter(letter_tokens[0])
        b = _first_letter(letter_tokens[1])
        initials = ((a or "") + (b or ""))
        return initials.upper() if initials else "?"
    elif len(letter_tokens) == 1:
        # Toma las dos primeras letras del único token
        letters = [c for c in letter_tokens[0] if _is_letter(c)]
        if not letters:
            # Debería estar cubierto por el else, pero por si acaso
            base = _strip_invisible(clean)[:2]
            return base or "?"
        return "".join(letters[:2]).upper()

    # No hay letras (probablemente emojis o símbolos)
    visible = _strip_invisible(clean)
    if not visible:
        return "?"
    # Intenta devolver hasta 2 símbolos visibles
    return visible[:2]

