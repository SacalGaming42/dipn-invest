"""Education API endpoints — issues #34 #80 #209.

GET  /api/v1/education/modules                      list modules (tier-gated)
GET  /api/v1/education/modules/{slug}               module detail
GET  /api/v1/education/modules/{slug}/content       full prose content (markdown)
POST /api/v1/education/modules/{slug}/progress      mark complete + quiz score
GET  /api/v1/education/modules/{slug}/quiz          return quiz questions (no answers)
POST /api/v1/education/modules/{slug}/quiz/submit   validate answers, save score, return result
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.education import EducationModule, EducationProgress

_CONTENT_DIR = Path(__file__).resolve().parents[2] / "content" / "education"
_GLOSSARY_DIR = Path(__file__).resolve().parents[2] / "content" / "glossary"

router = APIRouter(prefix="/education", tags=["education"])


class ModuleResponse(BaseModel):
    id: int
    title: str
    slug: str
    content_type: str
    content_url: str | None
    order_index: int
    has_content: bool = False
    model_config = {"from_attributes": True}


class ModuleContentResponse(BaseModel):
    slug: str
    title: str
    content_markdown: str


class ProgressRequest(BaseModel):
    quiz_score: float | None = Field(default=None, ge=0, le=100)


class QuizQuestion(BaseModel):
    id: int
    question: str
    options: list[str]


class QuizSubmitRequest(BaseModel):
    answers: list[int]


class QuizSubmitResponse(BaseModel):
    score: float
    correct: int
    total: int
    results: list[bool]
    correct_answers: list[int]  # revealed only after submit, so UI can show review


def _module_to_response(module: EducationModule) -> ModuleResponse:
    has_content = (_CONTENT_DIR / f"{module.slug}.md").exists()
    return ModuleResponse(
        id=module.id,
        title=module.title,
        slug=module.slug,
        content_type=module.content_type,
        content_url=module.content_url,
        order_index=module.order_index,
        has_content=has_content,
    )


@router.get("/modules", response_model=list[ModuleResponse])
async def list_modules(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ModuleResponse]:
    query = select(EducationModule).order_by(EducationModule.order_index)
    if current_user.subscription_tier != "premium":
        query = query.where(EducationModule.content_type == "basic")

    result = await db.execute(query)
    return [_module_to_response(m) for m in result.scalars().all()]


@router.get("/modules/{slug}", response_model=ModuleResponse)
async def get_module(
    slug: str,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ModuleResponse:
    result = await db.execute(
        select(EducationModule).where(EducationModule.slug == slug)
    )
    module = result.scalar_one_or_none()
    if not module:
        raise HTTPException(status_code=404, detail={"error": "module_not_found", "code": "MOD_404"})

    if module.content_type != "basic" and current_user.subscription_tier != "premium":
        raise HTTPException(
            status_code=403,
            detail={
                "error": "premium_required",
                "code": "PREM_REQUIRED",
                "message": "Upgrade to Premium to access advanced modules.",
            },
        )
    return _module_to_response(module)


@router.get("/modules/{slug}/content", response_model=ModuleContentResponse)
async def get_module_content(
    slug: str,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ModuleContentResponse:
    result = await db.execute(
        select(EducationModule).where(EducationModule.slug == slug)
    )
    module = result.scalar_one_or_none()
    if not module:
        raise HTTPException(status_code=404, detail={"error": "module_not_found", "code": "MOD_404"})

    if module.content_type != "basic" and current_user.subscription_tier != "premium":
        raise HTTPException(
            status_code=403,
            detail={"error": "premium_required", "code": "PREM_REQUIRED"},
        )

    content_file = _CONTENT_DIR / f"{slug}.md"
    if not content_file.exists():
        raise HTTPException(status_code=404, detail={"error": "content_not_found", "code": "CONTENT_404"})

    return ModuleContentResponse(
        slug=module.slug,
        title=module.title,
        content_markdown=content_file.read_text(encoding="utf-8-sig"),
    )


@router.post("/modules/{slug}/progress", status_code=204)
async def mark_progress(
    slug: str,
    body: ProgressRequest,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    mod_result = await db.execute(
        select(EducationModule).where(EducationModule.slug == slug)
    )
    module = mod_result.scalar_one_or_none()
    if not module:
        raise HTTPException(status_code=404, detail={"error": "module_not_found", "code": "MOD_404"})

    prog_result = await db.execute(
        select(EducationProgress).where(
            EducationProgress.user_id == current_user.id,
            EducationProgress.module_id == module.id,
        )
    )
    progress = prog_result.scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if progress:
        progress.completed_at = now
        progress.quiz_score = body.quiz_score
    else:
        progress = EducationProgress(
            user_id=current_user.id,
            module_id=module.id,
            completed_at=now,
            quiz_score=body.quiz_score,
        )
        db.add(progress)

    await db.commit()


# ── Quiz endpoints ─────────────────────────────────────────────────────────────

def _load_quiz(slug: str) -> list[dict]:
    quiz_file = _CONTENT_DIR / f"{slug}.quiz.json"
    if not quiz_file.exists():
        return []
    return json.loads(quiz_file.read_text(encoding="utf-8"))


async def _get_module_or_404(slug: str, current_user, db: AsyncSession) -> EducationModule:
    result = await db.execute(select(EducationModule).where(EducationModule.slug == slug))
    module = result.scalar_one_or_none()
    if not module:
        raise HTTPException(status_code=404, detail={"error": "module_not_found", "code": "MOD_404"})
    if module.content_type != "basic" and current_user.subscription_tier != "premium":
        raise HTTPException(status_code=403, detail={"error": "premium_required", "code": "PREM_REQUIRED"})
    return module


@router.get("/modules/{slug}/quiz", response_model=list[QuizQuestion])
async def get_quiz(
    slug: str,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[QuizQuestion]:
    await _get_module_or_404(slug, current_user, db)
    questions = _load_quiz(slug)
    if not questions:
        raise HTTPException(status_code=404, detail={"error": "quiz_not_found", "code": "QUIZ_404"})
    return [QuizQuestion(id=q["id"], question=q["question"], options=q["options"]) for q in questions]


@router.post("/modules/{slug}/quiz/submit", response_model=QuizSubmitResponse)
async def submit_quiz(
    slug: str,
    body: QuizSubmitRequest,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> QuizSubmitResponse:
    module = await _get_module_or_404(slug, current_user, db)
    questions = _load_quiz(slug)
    if not questions:
        raise HTTPException(status_code=404, detail={"error": "quiz_not_found", "code": "QUIZ_404"})
    if len(body.answers) != len(questions):
        raise HTTPException(
            status_code=422,
            detail={"error": "answer_count_mismatch", "expected": len(questions), "got": len(body.answers)},
        )

    results = [body.answers[i] == q["correct"] for i, q in enumerate(questions)]
    correct = sum(results)
    score = round(correct / len(questions) * 100, 1)

    # Persist score — reuse mark_progress logic
    prog_result = await db.execute(
        select(EducationProgress).where(
            EducationProgress.user_id == current_user.id,
            EducationProgress.module_id == module.id,
        )
    )
    progress = prog_result.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if progress:
        if progress.quiz_score is None or score > progress.quiz_score:
            progress.quiz_score = score
        progress.completed_at = now
    else:
        progress = EducationProgress(
            user_id=current_user.id,
            module_id=module.id,
            completed_at=now,
            quiz_score=score,
        )
        db.add(progress)
    await db.commit()

    return QuizSubmitResponse(
        score=score,
        correct=correct,
        total=len(questions),
        results=results,
        correct_answers=[q["correct"] for q in questions],
    )


# ---------------------------------------------------------------------------
# Glossary endpoints — issue #261
# ---------------------------------------------------------------------------

def _parse_glossary_frontmatter(text: str) -> tuple[dict, str]:
    """Parse YAML-ish frontmatter between --- delimiters."""
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    fm_raw, body = parts[1], parts[2]
    meta: dict = {}
    for line in fm_raw.splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip().strip('"\'')
    return meta, body.strip()


class GlossaryTerm(BaseModel):
    slug: str
    title: str
    category: str


class GlossaryTermDetail(BaseModel):
    slug: str
    title: str
    category: str
    content_markdown: str


# Glossary markdowns are static content shipped with the image — parse once
# per process instead of re-reading every file on every request (sync I/O on
# the event loop). slug → (title, category, body).
_glossary_cache: dict[str, tuple[str, str, str]] | None = None


def _load_glossary() -> dict[str, tuple[str, str, str]]:
    global _glossary_cache
    if _glossary_cache is None:
        cache: dict[str, tuple[str, str, str]] = {}
        if _GLOSSARY_DIR.exists():
            for f in sorted(_GLOSSARY_DIR.glob("*.md")):
                text = f.read_text(encoding="utf-8")
                meta, body = _parse_glossary_frontmatter(text)
                slug = meta.get("slug", f.stem)
                cache[slug] = (meta.get("title", f.stem), meta.get("category", "General"), body)
        _glossary_cache = cache
    return _glossary_cache


@router.get("/glossary", response_model=list[GlossaryTerm])
async def list_glossary(
    current_user=Depends(get_current_user),
) -> list[GlossaryTerm]:
    terms = [
        GlossaryTerm(slug=slug, title=title, category=category)
        for slug, (title, category, _) in _load_glossary().items()
    ]
    return sorted(terms, key=lambda t: t.title)


@router.get("/glossary/{slug}", response_model=GlossaryTermDetail)
async def get_glossary_term(
    slug: str,
    current_user=Depends(get_current_user),
) -> GlossaryTermDetail:
    entry = _load_glossary().get(slug)
    if entry is None:
        raise HTTPException(status_code=404, detail={"error": "term_not_found", "code": "GLOSS_404"})
    title, category, body = entry
    return GlossaryTermDetail(
        slug=slug,
        title=title,
        category=category,
        content_markdown=body,
    )
