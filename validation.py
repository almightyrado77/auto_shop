import re
from decimal import Decimal, InvalidOperation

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

def parse_price(text):
    """Връща Decimal или None. Позволява 0-100000 с до 2 знака след запетаята."""
    try:
        value = Decimal(text.strip().replace(",", "."))
    except InvalidOperation:
        return None
    if not value.is_finite() or value < 0 or value > 100000:
        return None
    if value.as_tuple().exponent < -2:
        return None
    return value


def parse_attributes(text):
    """Чете редове във вид „Име: стойност“. Връща (списък, грешки)."""
    attributes, errors = [], []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        name, sep, value = line.partition(":")
        name, value = name.strip(), value.strip()
        if not sep or not name or not value or len(name) > 100 or len(value) > 200:
            errors.append(f"Характеристиката „{line[:40]}“ трябва да е във вида „Име: стойност“.")
            continue
        attributes.append((name, value))
    if len(attributes) > 20:
        errors.append("Максимум 20 характеристики.")
    return attributes, errors