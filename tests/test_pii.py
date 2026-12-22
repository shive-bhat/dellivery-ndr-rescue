import logging

from app.pii import Masker, mask, mask_phone, PIIFilter


def test_phone_variants():
    for s in ["call 9876543210", "+91 98765 43210", "91-9876543210", "98765-43210"]:
        assert "[PHONE]" in mask(s), s
        assert "98765" not in mask(s), s


def test_email_pincode_and_long_id():
    out = mask("mail a.b@x.co, pin 411001, card 1234567890123456")
    assert "[EMAIL]" in out and "[PINCODE]" in out and "[ID]" in out
    assert "411001" not in out and "1234567890" not in out


def test_house_numbers():
    assert "[HOUSE]" in mask("Flat 12B, Green Park")
    assert "[HOUSE]" in mask("house no 7/3 near temple")


def test_names_masked_only_when_given():
    assert "Asha" in mask("Asha wants delivery tomorrow")
    assert "Asha" not in Masker(["Asha Verma"]).mask("Asha wants delivery tomorrow")


def test_short_name_tokens_not_masked():
    # tokens under 3 chars would shred normal words
    assert Masker(["Al Ko"]).mask("all good") == "all good"


def test_nothing_to_mask_is_unchanged():
    s = "kal subah aa jao"
    assert mask(s) == s


def test_mask_phone_keeps_last_four_only():
    assert mask_phone("+91 98765 43210") == "********3210"
    assert mask_phone(None) == ""


def test_log_filter_masks_message_and_args():
    rec = logging.LogRecord("x", logging.INFO, "f", 1, "phone %s", ("9876543210",), None)
    PIIFilter().filter(rec)
    assert "9876543210" not in rec.getMessage()
