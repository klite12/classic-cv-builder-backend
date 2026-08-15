from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, EmailStr


# ---- Auth ----

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MeResponse(BaseModel):
    id: str
    email: str
    plan: str
    is_premium: bool
    premium_until: Optional[datetime] = None

    class Config:
        from_attributes = True


# ---- Documents ----

class DocumentIn(BaseModel):
    kind: Literal["cv", "letter"]
    name: str
    data: dict  # the full CV or letter JSON from the frontend


class DocumentOut(BaseModel):
    id: str
    kind: str
    name: str
    data: dict
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---- AI ----

class ImproveSummaryRequest(BaseModel):
    full_name: str = ""
    title: str = ""
    draft_summary: str
    experience_context: str = ""


class ImproveExperienceRequest(BaseModel):
    job_title: str = ""
    company: str = ""
    draft_description: str


class ReviewCvRequest(BaseModel):
    cv_summary_json: dict  # a trimmed-down structural summary, not the raw form


class GenerateCoverLetterRequest(BaseModel):
    style: str
    full_name: str
    job_title: str
    company: str
    hiring_manager: str = ""
    job_description: str = ""
    experience: str = ""
    skills: str = ""
    education: str = ""
    additional_info: str = ""


class TransformLetterRequest(BaseModel):
    content: str
    transform: Literal["shorter", "professional", "tone"]


class AiTextResponse(BaseModel):
    text: str


# ---- Billing ----

class CheckoutSessionResponse(BaseModel):
    checkout_url: str


class GooglePlayVerifyRequest(BaseModel):
    purchase_token: str
    product_id: str


class BillingStatusResponse(BaseModel):
    plan: str
    is_premium: bool
    premium_until: Optional[datetime] = None
