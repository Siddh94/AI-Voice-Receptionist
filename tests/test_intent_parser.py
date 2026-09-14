from brain.intent_parser import (
    is_acknowledgment,
    is_hindi_session,
    is_info_question,
    parse_booking_slots,
)


def test_is_acknowledgment():
    assert is_acknowledgment("ok")
    assert is_acknowledgment("sure")
    assert is_acknowledgment("haan")
    assert not is_acknowledgment("I want to book a table for tomorrow")


def test_is_info_question():
    assert is_info_question("What is the cover charge?")
    assert is_info_question("Tell me about the dress code")
    assert not is_info_question("VIP table please")


def test_parse_booking_slots():
    slots = parse_booking_slots("I want to reserve a table for tomorrow at 8pm", latest_user="tomorrow 8pm")
    assert slots["book_intent"] is True
    assert slots["has_when"] is True
    assert slots["has_table"] is False

    slots_full = parse_booking_slots(
        "I want to reserve a table for tomorrow at 8pm VIP preferred",
        latest_user="VIP preferred",
    )
    assert slots_full["has_table"] is True


def test_is_hindi_session():
    assert is_hindi_session([], "Mujhe kal ke liye table book karni hai")
    assert is_hindi_session([], "Can we speak in Hindi please?")
    assert not is_hindi_session([], "What are your operating hours on Friday?")
