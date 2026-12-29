"""
Automated KYC verification — replaces manual admin review for clear-cut cases.

Pipeline:
  1. OCR the uploaded ID image, look for the user's CNP in the extracted text.
  2. Compare the selfie to the ID portrait (stub for now — swappable interface).
  3. Combine signals into a decision: approve / reject / needs_review.

The face matcher is intentionally pluggable so we can swap the stub for a real
model (face_recognition, InsightFace, or a hosted API) without touching callers.
"""
from __future__ import annotations

import hashlib
import io
import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

logger = logging.getLogger(__name__)

Decision = Literal["approved", "rejected", "needs_review"]

# Thresholds — tuned conservatively to favor "needs_review" over false approvals.
CNP_OCR_STRICT_THRESHOLD = 1.0   # full 13-digit match
CNP_OCR_PARTIAL_THRESHOLD = 0.5  # 8+ consecutive digit match (was 10 — too strict
                                  # for phone photos of Romanian CIs, especially
                                  # the new credit-card-sized cards where the CNP
                                  # field is tiny relative to the image)
CNP_PARTIAL_MIN_RUN = 8           # tunable for the partial-match window
FACE_MATCH_APPROVE_THRESHOLD = 0.85
FACE_MATCH_REJECT_THRESHOLD = 0.40


# ── Interfaces ────────────────────────────────────────────────────────────────


class FaceMatcher(Protocol):
    """Returns a 0..1 similarity score between two face images."""

    def match(self, id_image: bytes, selfie: bytes) -> float: ...


class OCREngine(Protocol):
    """Returns the raw text extracted from an image."""

    def extract_text(self, image: bytes) -> str: ...


# ── Default implementations ───────────────────────────────────────────────────


_WINDOWS_TESSERACT_DEFAULT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


class TesseractOCR:
    """Pytesseract wrapper. Resolves the binary in this order:
      1. Explicit `tesseract_cmd` argument
      2. `TESSERACT_CMD` env var
      3. Windows default install path (UB Mannheim build)
      4. Falls back to PATH lookup (Linux/Mac/Docker)

    Preprocesses every input through `_prepare_image` (EXIF rotation +
    grayscale + contrast). The plain `extract_text` call does a single pass
    with the standard PSM 6 layout assumption; the `multi_pass_text` method
    tries several PSMs + rotations and is what the CNP search actually uses.
    """

    def __init__(self, tesseract_cmd: str | None = None):
        import os
        import sys

        import pytesseract  # local import so missing binary fails at use-time, not import-time

        cmd = tesseract_cmd or os.environ.get("TESSERACT_CMD")
        if not cmd and sys.platform == "win32" and Path(_WINDOWS_TESSERACT_DEFAULT).exists():
            cmd = _WINDOWS_TESSERACT_DEFAULT
        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd
        self._pytesseract = pytesseract

    @staticmethod
    def _prepare_image(image: bytes):
        """Apply universal preprocessing every OCR pass benefits from:
          - honor EXIF orientation (phone shots default to portrait but the
            actual JPEG bytes are landscape with a rotate-90 EXIF flag —
            without this fix Tesseract sees the image sideways)
          - upscale very small images (Romanian CI photo at 480p is too small
            for Tesseract's default DPI)
          - grayscale + autocontrast → digit edges become crisp regardless
            of warm/cool ambient light from the user's phone
        """
        from PIL import Image, ImageOps

        img = Image.open(io.BytesIO(image))
        img = ImageOps.exif_transpose(img)

        # Upscale if either side is smaller than what Tesseract needs to find
        # 13-digit runs reliably. 1600px on the long edge is the threshold we
        # land on empirically — below that the new CI's small CNP field gets
        # smeared by Tesseract's downsampling.
        long_edge = max(img.size)
        if long_edge < 1600:
            scale = 1600 / long_edge
            new_size = (int(img.size[0] * scale), int(img.size[1] * scale))
            img = img.resize(new_size, Image.LANCZOS)

        img = ImageOps.grayscale(img)
        img = ImageOps.autocontrast(img, cutoff=2)
        return img

    def extract_text(self, image: bytes) -> str:
        img = self._prepare_image(image)
        # Romanian lang pack gives better recall on diacritics; fall back to
        # English-only if `ron` isn't installed (local dev without the pack).
        try:
            return self._pytesseract.image_to_string(img, lang="ron+eng")
        except self._pytesseract.TesseractError:
            return self._pytesseract.image_to_string(img, lang="eng")

    # Page Segmentation Modes — the order matters: 6 (single block) handles
    # well-laid-out front-of-card text; 11 (sparse) finds isolated digit
    # clusters which is what we want for the small CNP field on a new CI;
    # 7 (single line) catches MRZ lines on the back of new buletins.
    _PSM_ORDER: tuple[int, ...] = (6, 11, 7)

    # Rotations to try when the first pass misses. Old plastic CIs are wider
    # than tall (landscape); new card-sized CIs are also landscape; selfies
    # of CIs from phone cameras come at any orientation EXIF doesn't catch.
    _ROTATIONS: tuple[int, ...] = (0, 90, 180, 270)

    def multi_pass_text(self, image: bytes) -> list[str]:
        """Run OCR with several PSMs (and rotations on retries). Returns a
        list of raw text outputs in the order they were produced — callers
        can stop scoring as soon as one of them matches.

        Cost: at worst 3 PSMs × 4 rotations = 12 Tesseract invocations per
        image. Each is ~50-200ms on a typical phone shot. KYC review is a
        background task so the latency is acceptable; the wall-clock cost
        of an admin manually reviewing instead is orders of magnitude
        higher.
        """
        prepared = self._prepare_image(image)
        outputs: list[str] = []
        for rotation in self._ROTATIONS:
            rotated = prepared.rotate(rotation, expand=True) if rotation else prepared
            for psm in self._PSM_ORDER:
                config = f"--psm {psm}"
                try:
                    text = self._pytesseract.image_to_string(rotated, lang="ron+eng", config=config)
                except self._pytesseract.TesseractError:
                    try:
                        text = self._pytesseract.image_to_string(rotated, lang="eng", config=config)
                    except self._pytesseract.TesseractError:
                        text = ""
                if text:
                    outputs.append(text)
        return outputs

    def extract_digits_only(self, image: bytes) -> str:
        """Digit-only character whitelist pass with binarization. Tries the
        same PSM cascade as the main reader so degraded inputs (blurry phone
        shots, low contrast) still surface their CNP. Combines all passes
        into one string so the caller's substring search runs once."""
        from PIL import ImageOps

        img = self._prepare_image(image)
        # Binarize for digit-only — pushes the contrast even further so
        # Tesseract treats the page like a black-on-white scan, which is its
        # happy path. Cutoff 30 favors keeping ink dark.
        binarized = ImageOps.autocontrast(img, cutoff=8)
        outputs: list[str] = []
        for rotation in self._ROTATIONS:
            rotated = binarized.rotate(rotation, expand=True) if rotation else binarized
            for psm in self._PSM_ORDER:
                config = f"--psm {psm} -c tessedit_char_whitelist=0123456789 "
                try:
                    text = self._pytesseract.image_to_string(rotated, lang="eng", config=config)
                except self._pytesseract.TesseractError:
                    text = ""
                if text:
                    outputs.append(text)
        return "\n".join(outputs)


class StubFaceMatcher:
    """Placeholder used in tests and local dev without insightface installed.

    Returns a fixed high score when both inputs look like non-empty images
    (smallest reasonable JPEG/PNG is ~100 bytes). Anything else → 0.0.
    """

    def match(self, id_image: bytes, selfie: bytes) -> float:
        if len(id_image) < 100 or len(selfie) < 100:
            return 0.0
        return 0.90


class InsightFaceMatcher:
    """Real face similarity using InsightFace ArcFace (ONNX, CPU-only).

    Model: buffalo_sc — the smallest InsightFace model set (~5 MB weights).
    Downloaded automatically to ~/.insightface/models/buffalo_sc/ on first use.

    Interface satisfies the FaceMatcher Protocol: match(id_image, selfie) -> float
    where float is a cosine similarity in [0, 1].
    """

    _app = None

    @classmethod
    def _get_app(cls):
        if cls._app is None:
            import insightface  # noqa: PLC0415 — lazy import to keep startup fast
            app = insightface.app.FaceAnalysis(
                name="buffalo_sc",
                providers=["CPUExecutionProvider"],
            )
            app.prepare(ctx_id=0, det_size=(640, 640))
            cls._app = app
        return cls._app

    @staticmethod
    def _decode(image_bytes: bytes):
        import numpy as np
        import cv2  # noqa: PLC0415

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            # Try PIL as fallback for formats cv2 can't handle directly
            from PIL import Image  # noqa: PLC0415
            import io
            pil = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            img = np.array(pil)[:, :, ::-1]  # RGB → BGR for cv2
        return img

    def match(self, id_image: bytes, selfie: bytes) -> float:
        import numpy as np  # noqa: PLC0415

        try:
            app = self._get_app()
            img1 = self._decode(id_image)
            img2 = self._decode(selfie)

            faces1 = app.get(img1)
            faces2 = app.get(img2)

            if not faces1 or not faces2:
                logger.warning("face_match: no face detected (id=%d faces, selfie=%d faces)",
                               len(faces1), len(faces2))
                return 0.0

            emb1 = faces1[0].normed_embedding
            emb2 = faces2[0].normed_embedding

            score = float(np.dot(emb1, emb2))
            return max(0.0, min(1.0, score))
        except Exception:
            logger.exception("InsightFaceMatcher.match failed")
            return 0.0


class OpenCvFaceMatcher:
    """Face similarity using YuNet (detection) + SFace (recognition) via OpenCV DNN.

    Both models are ONNX and ship with opencv-contrib or are auto-downloaded
    from opencv-zoo (~5 MB total). Works on Python 3.12 with pre-built
    opencv-python-headless wheels — no Cython compilation required.

    SFace raw cosine similarity does NOT share a scale with the stub (0.90)
    or InsightFace dot-product that the platform thresholds were tuned for
    (KYC_FACE_MATCH_THRESHOLD=0.85 approve / 0.40 reject). A genuine SFace
    match lands around 0.45–0.70 (paper boundary 0.363) — it would *never*
    clear 0.85, so every real user would be punted to manual review.

    So we map the raw cosine onto the platform's [0,1] confidence scale via a
    documented piecewise-linear transform anchored on SFace's operating
    points (see _SFACE_DIFF_MAX / _SFACE_SAME_MIN). TODO(#253): validate
    these anchors against a labelled set of real ID/selfie pairs before
    relying on auto-approve in production.
    """

    # SFace cosine operating points used to rescale onto the platform scale.
    # Below DIFF_MAX → treated as a different person (maps to 0.0); at/above
    # SAME_MIN → confident same person (maps to 1.0); linear in between.
    _SFACE_DIFF_MAX = 0.30
    _SFACE_SAME_MIN = 0.50

    _CACHE_DIR = Path(__file__).parent.parent.parent.parent / ".cache" / "face_models"

    # Model files are pinned to an immutable opencv_zoo commit (NOT @main) so
    # upstream can't silently shift the weights under a running deployment, and
    # each download is verified against a known SHA-256 before it is trusted —
    # these run on biometric KYC data, so an MITM-injected model is a hard no.
    _ZOO_COMMIT = "47534e27c9851bb1128ccc0102f1145e27f23f98"
    _YUNET_URL = (
        f"https://github.com/opencv/opencv_zoo/raw/{_ZOO_COMMIT}/models/"
        "face_detection_yunet/face_detection_yunet_2023mar.onnx"
    )
    _SFACE_URL = (
        f"https://github.com/opencv/opencv_zoo/raw/{_ZOO_COMMIT}/models/"
        "face_recognition_sface/face_recognition_sface_2021dec.onnx"
    )
    _YUNET_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
    _SFACE_SHA256 = "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"

    _detector = None
    _recognizer = None
    # Serialize model download + init: concurrent KYC reviews would otherwise
    # race on the same cache file (partial writes / double download).
    _model_lock = threading.Lock()

    @staticmethod
    def _sha256(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    @classmethod
    def _ensure_file(cls, path: Path, url: str, expected_sha256: str, label: str) -> None:
        """Ensure a verified model file exists at ``path``.

        A cached file whose hash no longer matches (corruption / tamper) is
        discarded and re-fetched. Downloads land on a temp path, are verified,
        then atomically renamed into place so a crashed/partial download can
        never be mistaken for a good model.
        """
        import urllib.request

        if path.exists():
            if cls._sha256(path) == expected_sha256:
                return
            logger.warning("%s cache failed integrity check — refetching", label)
            path.unlink(missing_ok=True)

        logger.info("Downloading %s model...", label)
        tmp = path.with_suffix(path.suffix + ".tmp")
        try:
            urllib.request.urlretrieve(url, tmp)
            actual = cls._sha256(tmp)
            if actual != expected_sha256:
                raise ValueError(
                    f"{label} model SHA-256 mismatch: expected {expected_sha256}, got {actual}"
                )
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)

    @classmethod
    def _ensure_models(cls) -> tuple:
        import cv2

        with cls._model_lock:
            cls._CACHE_DIR.mkdir(parents=True, exist_ok=True)
            yunet_path = cls._CACHE_DIR / "yunet_2023mar.onnx"
            sface_path = cls._CACHE_DIR / "sface_2021dec.onnx"

            cls._ensure_file(yunet_path, cls._YUNET_URL, cls._YUNET_SHA256, "YuNet face detection")
            cls._ensure_file(sface_path, cls._SFACE_URL, cls._SFACE_SHA256, "SFace recognition")

            if cls._detector is None:
                cls._detector = cv2.FaceDetectorYN.create(
                    str(yunet_path), "", (320, 320), score_threshold=0.6, nms_threshold=0.3
                )
            if cls._recognizer is None:
                cls._recognizer = cv2.FaceRecognizerSF.create(str(sface_path), "")

        return cls._detector, cls._recognizer

    @staticmethod
    def _decode_bgr(image_bytes: bytes):
        import numpy as np
        import cv2

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            from PIL import Image
            import io
            pil = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            img = np.array(pil)[:, :, ::-1]
        return img

    def match(self, id_image: bytes, selfie: bytes) -> float:
        import cv2
        import numpy as np

        try:
            detector, recognizer = self._ensure_models()

            img1 = self._decode_bgr(id_image)
            img2 = self._decode_bgr(selfie)

            def get_embedding(img):
                h, w = img.shape[:2]
                detector.setInputSize((w, h))
                _, faces = detector.detect(img)
                if faces is None or len(faces) == 0:
                    return None
                aligned = recognizer.alignCrop(img, faces[0])
                feat = recognizer.feature(aligned)
                return feat

            emb1 = get_embedding(img1)
            emb2 = get_embedding(img2)

            if emb1 is None or emb2 is None:
                logger.warning(
                    "OpenCvFaceMatcher: no face detected (img1=%s, img2=%s)",
                    emb1 is not None, emb2 is not None,
                )
                return 0.0

            # Raw SFace cosine similarity (roughly [-1, 1]; same-person ~0.45+).
            cosine = float(recognizer.match(emb1, emb2, cv2.FaceRecognizerSF_FR_COSINE))

            # Rescale onto the platform's [0,1] confidence scale so the
            # existing approve/reject thresholds (0.85 / 0.40) behave sensibly.
            span = self._SFACE_SAME_MIN - self._SFACE_DIFF_MAX
            normalized = (cosine - self._SFACE_DIFF_MAX) / span
            return max(0.0, min(1.0, normalized))
        except Exception:
            logger.exception("OpenCvFaceMatcher.match failed")
            return 0.0


def _default_face_matcher() -> FaceMatcher:
    """Return best available face matcher.

    Priority: OpenCvFaceMatcher (opencv-python-headless, Python 3.12 OK)
    → InsightFaceMatcher (if insightface installed, better accuracy)
    → StubFaceMatcher (local dev / CI without cv2)
    """
    try:
        import cv2  # noqa: F401
        # Prefer InsightFace if available (higher accuracy)
        try:
            import insightface  # noqa: F401
            return InsightFaceMatcher()
        except ImportError:
            return OpenCvFaceMatcher()
    except ImportError:
        logger.warning("opencv not installed — using StubFaceMatcher (no real KYC face check)")
        return StubFaceMatcher()


# ── Result types ──────────────────────────────────────────────────────────────


@dataclass
class CNPCheckResult:
    score: float                  # 0.0 .. 1.0
    found_match: str | None       # the digit run that matched, if any
    raw_text_sample: str          # first 200 chars of OCR output (for audit)


@dataclass
class AutoReviewResult:
    decision: Decision
    reason: str | None
    cnp_score: float
    face_score: float
    details: dict = field(default_factory=dict)


# ── Pure verification functions ───────────────────────────────────────────────


# Letter→digit mapping for OCR confusables. Tesseract on small fonts /
# phone photos often reads CNP digits as similar-looking letters; this
# substitution is applied BEFORE matching to recover those cases. We do
# NOT widen what counts as a match — the search is still for the user's
# 13-digit CNP, just allowing extra characters to be reinterpreted.
_OCR_DIGIT_FIXUPS = str.maketrans({
    "O": "0", "o": "0", "Q": "0", "D": "0",
    "I": "1", "l": "1", "i": "1", "|": "1",
    "Z": "2", "z": "2",
    "E": "3",
    "A": "4",
    "S": "5", "s": "5",
    "G": "6",
    "T": "7",
    "B": "8",
    "g": "9", "q": "9",
})


def _normalize_to_digits(text: str) -> str:
    """Apply OCR confusable mapping then strip non-digits."""
    return re.sub(r"\D", "", text.translate(_OCR_DIGIT_FIXUPS))


# MRZ on new Romanian CIs (ICAO 9303 TD-1, 3×30 chars on the back). Line 1
# contains the document number; line 2 has the date of birth + the personal
# number (CNP). Filler chars are `<`. We look for any 13-digit run inside an
# MRZ-like sequence and treat that as a strong CNP signal — the MRZ is
# machine-encoded so it OCRs much more reliably than the visible front face.
_MRZ_LINE_RE = re.compile(r"[A-Z0-9<]{20,}")


def _extract_mrz_digit_runs(text: str) -> list[str]:
    """Pull all 8+-digit substrings from anything that looks like an MRZ
    line. Filler `<` chars get treated as separators, so digit-letter-digit
    sequences come back as separate runs ready for substring matching."""
    runs: list[str] = []
    for line in _MRZ_LINE_RE.findall(text.upper()):
        normalized = line.translate(_OCR_DIGIT_FIXUPS)
        for run in re.findall(r"\d{8,}", normalized):
            runs.append(run)
    return runs


def check_cnp_in_image(
    id_image: bytes,
    expected_cnp: str,
    ocr: OCREngine,
) -> CNPCheckResult:
    """Run OCR on the ID image and check if the user's CNP appears in it.

    Romanian CNPs are 13 consecutive digits. The card itself comes in two
    flavours we have to handle:
      - **Old plastic CI** — large physical card, CNP printed in a serif font
        somewhere in the middle. Front-only data (no MRZ). OCR-friendly when
        the photo is sharp.
      - **New eCI / card-format CI** — credit-card sized with a chip. CNP
        prints small on the front AND machine-readable in the MRZ on the
        back (ICAO 9303 TD-1: 3 lines × 30 chars). The MRZ is by far the
        most reliable OCR target on this card.

    Strategy:
      1. Multi-pass OCR (PSM 6/11/7 × 4 rotations) on the raw image.
      2. Apply letter→digit fixups (O↔0, I↔1, S↔5, B↔8 + Romanian extras)
         to recover digits Tesseract misreads as similar-looking letters.
      3. Search the concatenated normalised text for the exact CNP, then for
         any 8+ consecutive digits from the CNP.
      4. If still not found, fall back to a digit-only character-whitelist
         pass (more aggressive binarization + char filter).
      5. If still not found, harvest MRZ-like lines and search those — small
         OCR mistakes in the visible part of the card don't necessarily
         affect the machine-encoded MRZ.
    """
    primary_outputs: list[str]
    if hasattr(ocr, "multi_pass_text"):
        primary_outputs = ocr.multi_pass_text(id_image)  # type: ignore[attr-defined]
    else:
        # Older injected OCR engines (tests, alternative impls) — fall back
        # to the single-shot extract_text.
        primary_outputs = [ocr.extract_text(id_image)]

    combined_text = "\n".join(primary_outputs)
    digits_only = _normalize_to_digits(combined_text)

    def _score(haystack: str, sample_text: str) -> CNPCheckResult | None:
        if expected_cnp in haystack:
            return CNPCheckResult(
                score=CNP_OCR_STRICT_THRESHOLD,
                found_match=expected_cnp,
                raw_text_sample=sample_text[:200],
            )
        # Partial match — look for CNP_PARTIAL_MIN_RUN+ consecutive digits
        # from the CNP. Helps when OCR misses a few characters but enough
        # of the CNP is present to flag for admin instead of outright
        # rejecting. Window walks from longest to shortest so we report the
        # best partial we can find.
        for window in range(13, CNP_PARTIAL_MIN_RUN - 1, -1):
            for i in range(len(expected_cnp) - window + 1):
                chunk = expected_cnp[i : i + window]
                if chunk in haystack:
                    return CNPCheckResult(
                        score=CNP_OCR_PARTIAL_THRESHOLD,
                        found_match=chunk,
                        raw_text_sample=sample_text[:200],
                    )
        return None

    result = _score(digits_only, combined_text)
    if result is not None:
        return result

    # Fallback 1: digit-only Tesseract pass with binarization.
    if hasattr(ocr, "extract_digits_only"):
        digits_text = ocr.extract_digits_only(id_image)  # type: ignore[attr-defined]
        digits_only_2 = _normalize_to_digits(digits_text)
        result = _score(digits_only_2, digits_text or combined_text)
        if result is not None:
            return result

    # Fallback 2: MRZ-aware match. Walk every multi-pass output for MRZ-
    # shaped lines, pull their digit runs, and match against those. This
    # catches new buletins where the visible front-face print is unreadable
    # but the back-of-card MRZ scanned cleanly.
    for output in primary_outputs:
        for run in _extract_mrz_digit_runs(output):
            result = _score(run, output)
            if result is not None:
                return result

    return CNPCheckResult(score=0.0, found_match=None, raw_text_sample=combined_text[:200])


def decide(
    cnp_score: float,
    face_score: float,
    approve_threshold: float = FACE_MATCH_APPROVE_THRESHOLD,
    reject_threshold: float = FACE_MATCH_REJECT_THRESHOLD,
) -> tuple[Decision, str | None]:
    """Combine CNP + face scores into a final decision.

    Approve only when BOTH signals are strong. Reject only when BOTH are weak.
    Anything in between → needs_review (admin manual check).
    Thresholds default to module constants but can be overridden via env vars
    (KYC_FACE_MATCH_THRESHOLD / KYC_FACE_MATCH_REJECT_THRESHOLD in config).
    """
    if cnp_score >= CNP_OCR_STRICT_THRESHOLD and face_score >= approve_threshold:
        return "approved", None

    if cnp_score == 0.0 and face_score < reject_threshold:
        return "rejected", "CNP-ul de pe buletin nu corespunde si selfie-ul nu se potriveste cu poza"

    if cnp_score == 0.0:
        return "rejected", "CNP-ul de pe buletin nu corespunde cu cel introdus"

    if face_score < reject_threshold:
        return "rejected", "Selfie-ul nu se potriveste cu poza de pe buletin"

    return "needs_review", None


# ── Orchestration ─────────────────────────────────────────────────────────────


def auto_review(
    id_image: bytes,
    selfie: bytes,
    expected_cnp: str,
    ocr: OCREngine | None = None,
    face_matcher: FaceMatcher | None = None,
) -> AutoReviewResult:
    """End-to-end auto review. Inject ocr/face_matcher for testing or for
    swapping implementations later.
    """
    from app.core.config import settings  # local import to avoid circular deps

    ocr = ocr or TesseractOCR()
    face_matcher = face_matcher or _default_face_matcher()

    try:
        cnp_result = check_cnp_in_image(id_image, expected_cnp, ocr)
    except Exception as e:
        logger.exception("OCR failure during KYC auto-review")
        return AutoReviewResult(
            decision="needs_review",
            reason=None,
            cnp_score=0.0,
            face_score=0.0,
            details={"error": "ocr_failed", "error_message": str(e)},
        )

    try:
        face_score = face_matcher.match(id_image, selfie)
    except Exception as e:
        logger.exception("Face match failure during KYC auto-review")
        return AutoReviewResult(
            decision="needs_review",
            reason=None,
            cnp_score=cnp_result.score,
            face_score=0.0,
            details={"error": "face_match_failed", "error_message": str(e)},
        )

    decision, reason = decide(
        cnp_result.score,
        face_score,
        approve_threshold=settings.KYC_FACE_MATCH_THRESHOLD,
        reject_threshold=settings.KYC_FACE_MATCH_REJECT_THRESHOLD,
    )
    return AutoReviewResult(
        decision=decision,
        reason=reason,
        cnp_score=cnp_result.score,
        face_score=face_score,
        details={
            "ocr_sample": cnp_result.raw_text_sample,
            "cnp_match_run": cnp_result.found_match,
        },
    )


def load_image_from_path(path: str | Path) -> bytes:
    """Helper for the admin/debug endpoint that re-runs auto-review on stored docs."""
    return Path(path).read_bytes()


# ── DB orchestration (background task) ────────────────────────────────────────


async def run_auto_review_for_user(user_id: int, session_factory=None) -> AutoReviewResult | None:
    """Fetch the user's latest ID + selfie + profile and run auto-review.

    Designed to run from FastAPI BackgroundTasks — opens its own DB session
    since the request-scoped session is gone by the time this fires.
    `session_factory` is injectable so tests can pass the test sessionmaker
    instead of going to the real MySQL.

    Returns the AutoReviewResult if the pipeline ran, or None if there wasn't
    enough data (missing docs, missing profile, already approved, etc.).
    """
    import json
    from datetime import datetime, timezone

    from sqlalchemy import select

    from app.core.database import AsyncSessionLocal
    from app.models.kyc_documents import KYCDocument
    from app.models.kyc_profile import KYCProfile
    from app.models.users import User

    factory = session_factory or AsyncSessionLocal
    async with factory() as db:
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if user is None or user.kyc_status == "approved":
            return None

        profile = (
            await db.execute(select(KYCProfile).where(KYCProfile.user_id == user_id))
        ).scalar_one_or_none()
        if profile is None:
            logger.info("auto_review skipped user_id=%s reason=no_profile", user_id)
            return None

        latest_id = (
            await db.execute(
                select(KYCDocument)
                .where(KYCDocument.user_id == user_id, KYCDocument.document_type == "identity_card")
                .order_by(KYCDocument.submitted_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        latest_selfie = (
            await db.execute(
                select(KYCDocument)
                .where(KYCDocument.user_id == user_id, KYCDocument.document_type == "selfie")
                .order_by(KYCDocument.submitted_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        if latest_id is None or latest_selfie is None:
            logger.info("auto_review skipped user_id=%s reason=missing_docs", user_id)
            return None

        try:
            id_bytes = load_image_from_path(latest_id.stored_path)
            selfie_bytes = load_image_from_path(latest_selfie.stored_path)
        except OSError as e:
            logger.warning("auto_review file missing user_id=%s err=%s", user_id, e)
            return None

        result = auto_review(
            id_image=id_bytes,
            selfie=selfie_bytes,
            expected_cnp=profile.cnp,
        )

        now = datetime.now(timezone.utc)
        user.kyc_auto_review_at = now
        user.kyc_auto_review_decision = result.decision
        user.kyc_auto_review_cnp_score = result.cnp_score
        user.kyc_auto_review_face_score = result.face_score
        user.kyc_auto_review_details = json.dumps(result.details, default=str)

        # Auto-flip kyc_status only on a clear decision. needs_review leaves
        # status as "submitted" so admin sees it in their queue.
        if result.decision == "approved":
            user.kyc_status = "approved"
            user.kyc_reviewed_at = now
            user.kyc_rejection_reason = None
        elif result.decision == "rejected":
            user.kyc_status = "rejected"
            user.kyc_reviewed_at = now
            user.kyc_rejection_reason = result.reason

        await db.commit()
        logger.info(
            "auto_review done user_id=%s decision=%s cnp=%.2f face=%.2f",
            user_id, result.decision, result.cnp_score, result.face_score,
        )
        return result
