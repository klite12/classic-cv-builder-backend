# Classic CV Builder — API

A FastAPI backend for the Classic CV Builder app: user accounts, saved
documents, an AI proxy (so your Anthropic key never sits in the app), and
subscription handling for both a web (Stripe) and Android (Google Play
Billing) release.

## Why a backend at all

The React prototype stores everything in the browser and calls the AI
directly from the client. That's fine for a demo, but it means:
- anyone can lift your AI usage and run up your bill
- "premium" status lives only on the user's device — trivial to fake
- nothing survives a reinstall or works across devices

This backend fixes all three: the AI key lives only on the server, every
AI call and document is tied to a logged-in user, and subscription status
is verified against Stripe / Google Play — not trusted from the client.

## Project layout

```
backend/
  main.py                  FastAPI app, CORS, router wiring
  requirements.txt
  .env.example             copy to .env and fill in
  app/
    config.py              settings, loaded from .env
    database.py             SQLAlchemy engine/session
    models.py               User, Document, AiUsage tables
    schemas.py               request/response models
    auth.py                  password hashing, JWT, get_current_user
    routers/
      auth.py               /auth/register, /auth/login, /auth/me
      documents.py           /documents CRUD (free-tier limits enforced)
      ai.py                  /ai/* — server-side Claude calls, quota-gated
      billing.py             /billing/* — Stripe + Google Play
```

## Run it locally

```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then fill in ANTHROPIC_API_KEY at minimum
uvicorn main:app --reload
```

Open http://localhost:8000/docs for interactive API docs (Swagger UI) —
useful for testing endpoints before wiring up the frontend.

SQLite (the default) needs no setup and is genuinely fine until you have
real traffic. Swap `DATABASE_URL` for a Postgres URL when you outgrow it —
no code changes needed, SQLAlchemy handles both.

## How the pieces map to what you already have

- The React prototype's `newCV()` / `newCoverLetter()` JSON objects are
  exactly what you `POST`/`PUT` to `/documents` as the `data` field — no
  reshaping needed.
- Every "Improve with AI" / "Generate Cover Letter" / "Review" button in
  the prototype has a matching `/ai/...` endpoint here. Point the frontend
  at these instead of calling `api.anthropic.com` directly, and include
  the user's JWT in an `Authorization: Bearer <token>` header.
- Free users get `free_max_cvs`, `free_max_letters`, and
  `free_ai_calls_per_day` (all set in `config.py`) — change the numbers,
  not the logic, to tune the free tier.

## Wiring up subscriptions

**Stripe (web):**
1. Create a Product + recurring Price in the Stripe dashboard, put the
   price ID in `STRIPE_PRICE_ID`.
2. Frontend calls `POST /billing/stripe/create-checkout-session` (while
   logged in) and redirects the user to the returned `checkout_url`.
3. In the Stripe dashboard, add a webhook pointed at
   `https://your-api.com/billing/stripe/webhook`, subscribed to
   `checkout.session.completed`, `customer.subscription.updated`, and
   `customer.subscription.deleted`. Copy the signing secret into
   `STRIPE_WEBHOOK_SECRET`.
4. That webhook is what actually flips `user.plan` to `"premium"` — never
   trust a client-side "payment successful" message alone.

**Google Play Billing (once you publish the Android app):**
1. In Google Cloud Console, create a service account and grant it access
   to the Play Developer API for your app (Play Console → Users and
   permissions).
2. Put the service account's JSON key into `GOOGLE_SERVICE_ACCOUNT_JSON`
   (as a single-line string) and your app's package name into
   `GOOGLE_PLAY_PACKAGE_NAME`.
3. After Play Billing reports a purchase in the app, send the purchase
   token to `POST /billing/google-play/verify`. Call it again at app
   launch to catch cancellations/expirations — Google doesn't push
   updates to you without additional Pub/Sub setup (Real-time Developer
   Notifications), which is worth adding once this is live.

You don't need Google Play wired up to launch — ship free-only or
Stripe-only first, add Play Billing when you're actually ready to publish
on Android.

## Deploying for free

Any of these work well for a FastAPI app on a free tier:

- **Render** — free web service tier (`render.yaml` not included here,
  but Render can build straight from `requirements.txt` + a start command
  of `uvicorn main:app --host 0.0.0.0 --port $PORT`). Spins down when
  idle on the free tier, spins back up on the next request.
- **Fly.io** — small free allowance, `fly launch` picks up the FastAPI
  app automatically via a generated Dockerfile.
- **Railway** — small free monthly credit, similar deploy flow to Render.

Whichever you pick, set the same variables from `.env.example` as
environment variables in that platform's dashboard — don't commit `.env`.

## Security notes worth keeping in mind

- Generate a real `SECRET_KEY` before deploying — the placeholder value
  in `.env.example` is not safe to use as-is.
- CORS is locked to `CORS_ORIGINS` — add your deployed frontend URL there
  once you have one, don't leave it wide open in production.
- Passwords are hashed with bcrypt via passlib — never stored in plain
  text, never logged.
- The AI endpoints all require a valid login and count against the
  caller's own quota — there's no anonymous AI access.
