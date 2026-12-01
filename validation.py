import re

def has_meaningful_text(text, min_letters=4):
    """Проверява, че текстът прилича на описание, а не на числа или боклук.

    Изисква:
    - поне min_letters букви (кирилица и латиница се броят);
    - буквите да са поне 30% от символите (позволява номера на части);
    - поне 3 различни букви (за да не минава "ааааааа").
    """
    compact = "".join(text.split())
    letters = [ch.lower() for ch in compact if ch.isalpha()]

    if len(letters) < min_letters:
        return False
    if len(letters) / len(compact) < 0.3:
        return False
    if len(set(letters)) < min(3, min_letters):
        return False
    return True

def _is_simple_sequence(digits):
    steps = [(int(b) - int(a)) % 10 for a, b in zip(digits, digits[1:])]
    return all(s == 1 for s in steps) or all(s == 9 for s in steps)


def looks_like_part_number(value):
    """Проверява дали низът прилича на каталожен номер на авточаст."""
    cleaned = re.sub(r"[\s\-./]", "", value)

    if not (cleaned.isascii() and cleaned.isalnum()):
        return False
    if not 5 <= len(cleaned) <= 25:
        return False
    if not any(ch.isdigit() for ch in cleaned):
        return False
    if len(set(cleaned.lower())) < 3:
        return False
    if cleaned.isdigit() and (len(cleaned) < 7 or _is_simple_sequence(cleaned)):
        return False
    return True