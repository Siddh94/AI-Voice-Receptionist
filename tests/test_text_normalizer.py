from brain.text_normalizer import speak_for_phone


def test_speak_for_phone_currency():
    assert "rupees two thousand" in speak_for_phone("₹2000").lower()
    assert "forty thousand" in speak_for_phone("₹40,000").lower()


def test_speak_for_phone_whatsapp():
    normalized = speak_for_phone("+917447441771")
    assert "plus nine one" in normalized
    assert "seven four four seven four" in normalized


def test_speak_for_phone_clean_punctuation():
    text = "Hello -- welcome to Thalassa / Siolim!"
    normalized = speak_for_phone(text)
    assert "--" not in normalized
    assert " or " in normalized
    assert normalized[-1] in ".!?"
