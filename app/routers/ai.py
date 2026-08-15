import json
from datetime import date

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas, auth
from ..database import get_db
from ..config import settings

router = APIRouter(prefix="/ai", tags=["ai"])

NO_FABRICATION_RULE = (
    "Never invent employment history, companies, job titles, degrees, institutions, "
    "certifications, dates, skills, or achievements that are not present in the "
    "information given to you. Only rephrase, organize, and strengthen the language "
    "of what the user actually provided. If information is too thin to expand "
    "safely, keep it brief rather than inventing detail."
)


def _check_and_consume_quota(user: models.User, db: Session):
    """Premium users: unlimited. Free users: a small number of AI calls per day,
    tracked in the ai_usage table so it survives restarts/multiple servers."""
    if user.is_premium:
        return
    today = date.today()
    row = (
        db.query(models.AiUsage)
        .filter(models.AiUsage.user_id == user.id, models.AiUsage.day == today)
        .first()
    )
    if row is None:
        row = models.AiUsage(user_id=user.id, day=today, count=0)
        db.add(row)
    if row.count >= settings.free_ai_calls_per_day:
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED,
            f"Free plan includes {settings.free_ai_calls_per_day} AI actions per day. "
            "Upgrade to Premium for unlimited AI assistance.",
        )
    row.count += 1
    db.commit()


async def _call_claude(system: str, user_content: str) -> str:
    if not settings.anthropic_api_key:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "AI is not configured on the server.")
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": settings.anthropic_api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-6",
                "max_tokens": 1000,
                "system": system,
                "messages": [{"role": "user", "content": user_content}],
            },
        )
    if resp.status_code != 200:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"AI provider error: {resp.text[:200]}")
    data = resp.json()
    blocks = [b["text"] for b in data.get("content", []) if b.get("type") == "text"]
    return "\n".join(blocks).strip()


@router.post("/improve-summary", response_model=schemas.AiTextResponse)
async def improve_summary(
    payload: schemas.ImproveSummaryRequest,
    user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    _check_and_consume_quota(user, db)
    system = (
        "You are a professional CV writing assistant. Rewrite the user's professional "
        "summary into polished, concise, professional CV language (2-4 sentences). "
        f"{NO_FABRICATION_RULE} Return only the rewritten summary text, no preamble."
    )
    content = (
        f"Name/title: {payload.full_name}, {payload.title}\n"
        f"Draft summary: {payload.draft_summary}\n"
        f"Experience on file: {payload.experience_context or 'none listed'}"
    )
    return schemas.AiTextResponse(text=await _call_claude(system, content))


@router.post("/improve-experience", response_model=schemas.AiTextResponse)
async def improve_experience(
    payload: schemas.ImproveExperienceRequest,
    user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    _check_and_consume_quota(user, db)
    system = (
        "You are a professional CV writing assistant. Turn the user's job description "
        'into 2-4 strong professional bullet points (start each with "• "). '
        f"{NO_FABRICATION_RULE} Return only the bullets, one per line."
    )
    content = (
        f"Job title: {payload.job_title}\nCompany: {payload.company}\n"
        f"Description provided by user: {payload.draft_description}"
    )
    return schemas.AiTextResponse(text=await _call_claude(system, content))


@router.post("/review-cv", response_model=schemas.AiTextResponse)
async def review_cv(
    payload: schemas.ReviewCvRequest,
    user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    _check_and_consume_quota(user, db)
    system = (
        "You are a CV review assistant. Analyze the structure of the CV data (JSON) the "
        "user gives you and list up to 6 short, specific, actionable suggestions as bullet "
        "points — missing sections, weak or thin descriptions, formatting concerns, "
        "repeated information, or a lack of measurable achievements. Clearly distinguish "
        "suggestions (your opinion) from the user's facts. Do not invent or assume facts "
        'not present in the data. Keep each bullet under 20 words. Return only bullet '
        'points starting with "• ".'
    )
    return schemas.AiTextResponse(text=await _call_claude(system, json.dumps(payload.cv_summary_json)))


@router.post("/generate-cover-letter", response_model=schemas.AiTextResponse)
async def generate_cover_letter(
    payload: schemas.GenerateCoverLetterRequest,
    user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    _check_and_consume_quota(user, db)
    system = (
        f'You are a professional cover letter writer. Write a complete, ready-to-send '
        f'cover letter in a "{payload.style}" style/tone. {NO_FABRICATION_RULE} Use only '
        "the facts provided. Address it properly, keep it to 3-4 short paragraphs, and "
        "end with a professional sign-off using the candidate's name. Return only the "
        "letter text."
    )
    content = (
        f"Candidate: {payload.full_name}\n"
        f"Applying for: {payload.job_title} at {payload.company}\n"
        f"Hiring manager: {payload.hiring_manager or 'not specified — use a general professional greeting'}\n"
        f"Job description: {payload.job_description or 'not provided'}\n"
        f"Relevant experience: {payload.experience or 'not provided'}\n"
        f"Relevant skills: {payload.skills or 'not provided'}\n"
        f"Education: {payload.education or 'not provided'}\n"
        f"Additional info: {payload.additional_info or 'none'}"
    )
    return schemas.AiTextResponse(text=await _call_claude(system, content))


@router.post("/transform-letter", response_model=schemas.AiTextResponse)
async def transform_letter(
    payload: schemas.TransformLetterRequest,
    user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    _check_and_consume_quota(user, db)
    instructions = {
        "shorter": "Make it noticeably shorter and tighter while preserving the key facts and structure.",
        "professional": "Make the tone more formal and professional.",
        "tone": "Rewrite in a warmer, more personable tone while remaining professional.",
    }[payload.transform]
    system = f"You are a cover letter editor. {instructions} {NO_FABRICATION_RULE} Return only the revised letter text."
    return schemas.AiTextResponse(text=await _call_claude(system, payload.content))
