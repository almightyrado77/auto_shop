from validation import has_meaningful_text, looks_like_part_number


def test_accepts_normal_description():
    assert has_meaningful_text("Предни дискове и накладки")


def test_accepts_latin_description():
    assert has_meaningful_text("front brake pads")


def test_accepts_description_with_part_number():
    assert has_meaningful_text("Маркуч 8200123456")


def test_rejects_only_digits():
    assert not has_meaningful_text("123456")


def test_rejects_symbols():
    assert not has_meaningful_text("!!!!!!!!")


def test_rejects_repeated_letter():
    assert not has_meaningful_text("аааааааа")


def test_rejects_too_few_letters():
    assert not has_meaningful_text("12345 ab")

def test_accepts_alphanumeric_part_number():
    assert looks_like_part_number("1K0615301AA")


def test_accepts_part_number_with_dash():
    assert looks_like_part_number("04465-02220")


def test_accepts_part_number_with_spaces():
    assert looks_like_part_number("1K0 615 301 AA")


def test_accepts_long_numeric_part_number():
    assert looks_like_part_number("8200123456")


def test_rejects_short_number():
    assert not looks_like_part_number("123456")


def test_rejects_ascending_sequence():
    assert not looks_like_part_number("1234567")


def test_rejects_repeated_digit():
    assert not looks_like_part_number("1111111")


def test_rejects_letters_only():
    assert not looks_like_part_number("abcdefgh")