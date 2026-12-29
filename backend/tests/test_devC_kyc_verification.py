"""
Unit tests for app.services.kyc_verification — the auto-KYC pipeline that
replaces manual admin review for clear-cut cases.

Tests use a fake OCR engine and the StubFaceMatcher so they run without
requiring the tesseract binary or any real face model.
"""
from app.services.kyc_verification import (
    AutoReviewResult,
    CNP_OCR_PARTIAL_THRESHOLD,
    CNP_OCR_STRICT_THRESHOLD,
    StubFaceMatcher,
    auto_review,
    check_cnp_in_image,
    decide,
)


class FakeOCR:
    def __init__(self, text: str):
        self._text = text

    def extract_text(self, image: bytes) -> str:
        return self._text


class FakeFaceMatcher:
    def __init__(self, score: float):
        self._score = score

    def match(self, id_image: bytes, selfie: bytes) -> float:
        return self._score


VALID_CNP = "1850101221145"
# A small valid PNG (1x1 transparent) — 95 bytes is the smallest real image.
# We just need bytes long enough that StubFaceMatcher considers them images.
DUMMY_IMAGE = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200


# ── check_cnp_in_image ────────────────────────────────────────────────────────


def test_check_cnp_exact_match():
    ocr = FakeOCR(f"Some header\nCNP {VALID_CNP}\nMore noise")
    result = check_cnp_in_image(b"img", VALID_CNP, ocr)
    assert result.score == 1.0
    assert result.found_match == VALID_CNP


def test_check_cnp_match_with_ocr_spaces():
    # OCR commonly splits long digit runs with spaces — pipeline should normalize.
    ocr = FakeOCR(f"CNP {VALID_CNP[:6]} {VALID_CNP[6:]}")
    result = check_cnp_in_image(b"img", VALID_CNP, ocr)
    assert result.score == 1.0


def test_check_cnp_partial_match():
    # OCR drops 3 digits — should be flagged as partial (admin review).
    partial = VALID_CNP[:10]
    ocr = FakeOCR(f"Buletin RO {partial}xxx")
    result = check_cnp_in_image(b"img", VALID_CNP, ocr)
    assert result.score == 0.5
    assert result.found_match == partial


def test_check_cnp_no_match():
    ocr = FakeOCR("No digits visible at all in this scan")
    result = check_cnp_in_image(b"img", VALID_CNP, ocr)
    assert result.score == 0.0
    assert result.found_match is None


def test_check_cnp_different_cnp_in_image():
    # Image has someone else's CNP — must NOT auto-approve.
    other_cnp = "2950505414029"
    ocr = FakeOCR(f"CNP {other_cnp}")
    result = check_cnp_in_image(b"img", VALID_CNP, ocr)
    assert result.score < 1.0


# ── decide ────────────────────────────────────────────────────────────────────


def test_decide_approve_when_both_strong():
    decision, reason = decide(cnp_score=1.0, face_score=0.95)
    assert decision == "approved"
    assert reason is None


def test_decide_reject_when_both_weak():
    decision, reason = decide(cnp_score=0.0, face_score=0.20)
    assert decision == "rejected"
    assert "CNP" in reason and "selfie" in reason


def test_decide_reject_cnp_only_fail():
    decision, reason = decide(cnp_score=0.0, face_score=0.95)
    assert decision == "rejected"
    assert "CNP" in reason


def test_decide_reject_face_only_fail():
    decision, reason = decide(cnp_score=1.0, face_score=0.20)
    assert decision == "rejected"
    assert "Selfie" in reason or "selfie" in reason


def test_decide_needs_review_when_cnp_partial():
    # Partial CNP match — don't trust auto-approve, send to admin.
    decision, _ = decide(cnp_score=0.5, face_score=0.95)
    assert decision == "needs_review"


def test_decide_needs_review_when_face_borderline():
    decision, _ = decide(cnp_score=1.0, face_score=0.60)
    assert decision == "needs_review"


# ── auto_review (full pipeline) ───────────────────────────────────────────────


def test_auto_review_happy_path():
    result = auto_review(
        id_image=DUMMY_IMAGE,
        selfie=DUMMY_IMAGE,
        expected_cnp=VALID_CNP,
        ocr=FakeOCR(f"CNP {VALID_CNP}"),
        face_matcher=FakeFaceMatcher(0.95),
    )
    assert result.decision == "approved"
    assert result.cnp_score == 1.0
    assert result.face_score == 0.95


def test_auto_review_rejects_when_cnp_absent():
    result = auto_review(
        id_image=DUMMY_IMAGE,
        selfie=DUMMY_IMAGE,
        expected_cnp=VALID_CNP,
        ocr=FakeOCR("No digits here"),
        face_matcher=FakeFaceMatcher(0.95),
    )
    assert result.decision == "rejected"
    assert "CNP" in (result.reason or "")


def test_auto_review_handles_ocr_failure_gracefully():
    class BrokenOCR:
        def extract_text(self, image: bytes) -> str:
            raise RuntimeError("tesseract binary not found")

    result = auto_review(
        id_image=DUMMY_IMAGE,
        selfie=DUMMY_IMAGE,
        expected_cnp=VALID_CNP,
        ocr=BrokenOCR(),
        face_matcher=FakeFaceMatcher(0.95),
    )
    assert result.decision == "needs_review"
    assert result.details.get("error") == "ocr_failed"


def test_auto_review_handles_face_failure_gracefully():
    class BrokenMatcher:
        def match(self, id_image: bytes, selfie: bytes) -> float:
            raise RuntimeError("model load failure")

    result = auto_review(
        id_image=DUMMY_IMAGE,
        selfie=DUMMY_IMAGE,
        expected_cnp=VALID_CNP,
        ocr=FakeOCR(f"CNP {VALID_CNP}"),
        face_matcher=BrokenMatcher(),
    )
    assert result.decision == "needs_review"
    assert result.details.get("error") == "face_match_failed"


# ── StubFaceMatcher behavior ──────────────────────────────────────────────────


def test_stub_face_matcher_rejects_empty():
    assert StubFaceMatcher().match(b"", b"x" * 1000) == 0.0
    assert StubFaceMatcher().match(b"x" * 1000, b"") == 0.0


def test_stub_face_matcher_accepts_real_sized_images():
    score = StubFaceMatcher().match(b"x" * 500, b"y" * 500)
    assert score >= 0.85


# ── Multi-pass + MRZ + partial 8-digit threshold ─────────────────────────────


class FakeMultiPassOCR:
    """OCR engine that mimics the real TesseractOCR's `multi_pass_text` and
    `extract_digits_only` surface, but lets a test feed canned outputs.
    Exercises the cascade `check_cnp_in_image` runs through."""

    def __init__(
        self,
        passes: list[str] | None = None,
        digits_only_text: str = "",
    ):
        self._passes = passes or []
        self._digits = digits_only_text

    def extract_text(self, image: bytes) -> str:
        # Concatenated for compatibility with the simple-OCR fallback path.
        return "\n".join(self._passes)

    def multi_pass_text(self, image: bytes) -> list[str]:
        return list(self._passes)

    def extract_digits_only(self, image: bytes) -> str:
        return self._digits


def test_partial_match_now_triggers_at_eight_consecutive_digits():
    """The threshold dropped from 10 to 8 digits because phone shots of the
    new CI's small CNP field commonly OCR only the middle 8-10 digits
    clearly. Should land as a `needs_review` (partial score 0.5)."""
    ocr = FakeMultiPassOCR(passes=[f"noise {VALID_CNP[2:11]} more noise"])
    result = check_cnp_in_image(b"img", VALID_CNP, ocr)
    assert result.score == CNP_OCR_PARTIAL_THRESHOLD
    assert result.found_match == VALID_CNP[2:11]


def test_short_partial_below_eight_digits_does_not_match():
    """6 digits is not enough — must come back as `no match` so the pipeline
    sends a clean reject rather than a misleading needs_review."""
    ocr = FakeMultiPassOCR(passes=[f"only {VALID_CNP[:6]} here"])
    result = check_cnp_in_image(b"img", VALID_CNP, ocr)
    assert result.score == 0.0


def test_match_recovered_from_secondary_pass_when_first_fails():
    """Common production case: PSM 6 misses the CNP because the digits are
    sparse on the page, but PSM 11 (sparse text) finds them. The multi-pass
    output list concatenates all passes — substring search succeeds."""
    ocr = FakeMultiPassOCR(passes=[
        "garbage from psm 6 with no digits",
        f"sparse output {VALID_CNP} more",
    ])
    result = check_cnp_in_image(b"img", VALID_CNP, ocr)
    assert result.score == CNP_OCR_STRICT_THRESHOLD


def test_match_recovered_from_digits_only_fallback():
    """All primary passes miss, but the digit-only whitelist pass surfaces
    the CNP. Threshold for the fallback is the same — strict match wins."""
    ocr = FakeMultiPassOCR(
        passes=["nothing here", "still nothing"],
        digits_only_text=f"random {VALID_CNP} digits",
    )
    result = check_cnp_in_image(b"img", VALID_CNP, ocr)
    assert result.score == CNP_OCR_STRICT_THRESHOLD


def test_match_recovered_from_mrz_line():
    """New CI back face MRZ — TD-1 lines are 30 chars each. The CNP shows
    up inside a line with `<` filler around it. The MRZ fallback should
    pull the digit run out."""
    # Simulate a TD-1 MRZ second line — date_of_birth + sex + expiry + cnp + ...
    mrz_line = f"8501018F2501013ROU{VALID_CNP}<<"
    ocr = FakeMultiPassOCR(passes=[
        "front face had no readable CNP",
        f"IDROU<<<<<<<<<<<<<<<<<<<<<<<<<<\n{mrz_line}\nLASTNAME<<FIRSTNAME<<<<<<<<<<<"
    ])
    result = check_cnp_in_image(b"img", VALID_CNP, ocr)
    assert result.score == CNP_OCR_STRICT_THRESHOLD


def test_match_with_letter_digit_fixups_in_multipass():
    """OCR misreads digits as similar letters (0→O, 1→I, 5→S). The fixup
    table should still recover the match in the multi-pass cascade."""
    # Replace some digits with their look-alikes.
    confused = VALID_CNP.replace("0", "O").replace("1", "I").replace("5", "S")
    ocr = FakeMultiPassOCR(passes=[f"CNP {confused} in serif font"])
    result = check_cnp_in_image(b"img", VALID_CNP, ocr)
    assert result.score == CNP_OCR_STRICT_THRESHOLD


def test_multi_pass_legacy_engine_still_works():
    """Older injected OCR engines that don't implement `multi_pass_text`
    should fall back to single-shot `extract_text`. This is what the
    auto_review wrapper does when a test passes a basic FakeOCR."""
    class BasicOCR:
        def extract_text(self, image: bytes) -> str:
            return f"CNP {VALID_CNP}"

    result = check_cnp_in_image(b"img", VALID_CNP, BasicOCR())
    assert result.score == CNP_OCR_STRICT_THRESHOLD
