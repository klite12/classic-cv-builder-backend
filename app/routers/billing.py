import json
from datetime import datetime, timedelta

import httpx
import stripe
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from .. import models, schemas, auth
from ..database import get_db
from ..config import settings

router = APIRouter(prefix="/billing", tags=["billing"])
stripe.api_key = settings.stripe_secret_key


@router.get("/status", response_model=schemas.BillingStatusResponse)
def billing_status(user: models.User = Depends(auth.get_current_user)):
    return schemas.BillingStatusResponse(
        plan=user.plan, is_premium=user.is_premium, premium_until=user.premium_until
    )


# ---------------------------------------------------------------------------
# Stripe — for a web version of the app
# ---------------------------------------------------------------------------

@router.post("/stripe/create-checkout-session", response_model=schemas.CheckoutSessionResponse)
def create_checkout_session(
    user: models.User = Depends(auth.get_current_user), db: Session = Depends(get_db)
):
    if not settings.stripe_secret_key:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Stripe is not configured on the server.")

    if not user.stripe_customer_id:
        customer = stripe.Customer.create(email=user.email)
        user.stripe_customer_id = customer.id
        db.commit()

    session = stripe.checkout.Session.create(
        customer=user.stripe_customer_id,
        mode="subscription",
        line_items=[{"price": settings.stripe_price_id, "quantity": 1}],
        success_url=settings.stripe_success_url,
        cancel_url=settings.stripe_cancel_url,
        metadata={"user_id": user.id},
    )
    return schemas.CheckoutSessionResponse(checkout_url=session.url)


@router.post("/stripe/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    """Configure this URL in the Stripe dashboard (Developers -> Webhooks).
    Stripe calls this directly — it's not something the frontend hits."""
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")
    try:
        event = stripe.Webhook.construct_event(payload, sig_header, settings.stripe_webhook_secret)
    except (ValueError, stripe.error.SignatureVerificationError):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid webhook signature.")

    etype = event["type"]
    obj = event["data"]["object"]

    if etype == "checkout.session.completed":
        user_id = obj.get("metadata", {}).get("user_id")
        user = db.query(models.User).filter(models.User.id == user_id).first()
        if user:
            user.plan = "premium"
            user.premium_until = None  # subscription controls expiry via later events
            user.stripe_subscription_id = obj.get("subscription")
            db.commit()

    elif etype in ("customer.subscription.deleted", "customer.subscription.updated"):
        sub_status = obj.get("status")
        sub_id = obj.get("id")
        user = db.query(models.User).filter(models.User.stripe_subscription_id == sub_id).first()
        if user:
            if sub_status in ("active", "trialing"):
                user.plan = "premium"
            else:
                user.plan = "free"
            db.commit()

    return {"received": True}


# ---------------------------------------------------------------------------
# Google Play Billing — for the published Android app
# ---------------------------------------------------------------------------

async def _get_google_access_token() -> str:
    """Exchanges the service account credentials for an access token used to
    call the Play Developer API. Requires the service account to be granted
    'View financial data' access to the app in Play Console."""
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request as GoogleRequest

    if not settings.google_service_account_json:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Google Play billing is not configured.")

    info = json.loads(settings.google_service_account_json)
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/androidpublisher"]
    )
    creds.refresh(GoogleRequest())
    return creds.token


@router.post("/google-play/verify", response_model=schemas.BillingStatusResponse)
async def verify_google_play_purchase(
    payload: schemas.GooglePlayVerifyRequest,
    user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    """Call this from the Android app right after Play Billing reports a
    successful purchase, and again on app launch to confirm the subscription
    is still active (don't trust the on-device state alone)."""
    token = await _get_google_access_token()
    url = (
        "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/"
        f"{settings.google_play_package_name}/purchases/subscriptions/"
        f"{payload.product_id}/tokens/{payload.purchase_token}"
    )
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(url, headers={"Authorization": f"Bearer {token}"})

    if resp.status_code != 200:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Could not verify this purchase with Google Play.")

    data = resp.json()
    expiry_ms = int(data.get("expiryTimeMillis", 0))
    expiry = datetime.utcfromtimestamp(expiry_ms / 1000) if expiry_ms else None
    is_active = expiry is None or expiry > datetime.utcnow()

    user.google_play_purchase_token = payload.purchase_token
    user.plan = "premium" if is_active else "free"
    user.premium_until = expiry
    db.commit()

    return schemas.BillingStatusResponse(plan=user.plan, is_premium=user.is_premium, premium_until=user.premium_until)
