# KiranAI — Google Cloud Run preparation

This branch prepares a separate Cloud Run deployment path. It does not change the existing Render service, Neon database, or the `main` branch.

## Current application layout

- FastAPI entry point: `backend.main:app`
- Static web application: `frontend/`, mounted at `/app`
- PostgreSQL configuration: `DB_MODE=cloud` and `CLOUD_DB_*`
- PDF object storage: Supabase Storage
- AI provider: Google Gemini via `google-genai`
- Android package ID: `com.kiranai.app`

## Build locally (no Google Cloud billing required)

From the repository root:

```powershell
docker build -t kiranai-cloud-run:local .
docker run --rm -p 8080:8080 --env-file .env kiranai-cloud-run:local
```

The local `.env` file must contain valid test credentials. Never commit it. Check:

- `http://localhost:8080/health`
- `http://localhost:8080/app/`

A successful image build does not prove that external services are reachable. Test database, Supabase, SMTP and Gemini separately with non-production/test resources.

## Cloud Run deployment (requires billing to be enabled)

Cloud Run deployment and its container image build require a Google Cloud project with billing enabled and the required APIs enabled. This repository preparation does not enable billing or create paid resources.

After billing is intentionally enabled and a billing budget/alerts are configured:

1. Select the intended Google Cloud project.
2. Enable Cloud Run and Artifact Registry APIs.
3. Create or select a Cloud Run service in the chosen region.
4. Deploy from this repository root:

```bash
gcloud run deploy kiranai-api \
  --source . \
  --region asia-south1 \
  --port 8080 \
  --no-allow-unauthenticated
```

The command above intentionally keeps the service IAM-protected. Do not switch to public unauthenticated access until the app's authentication and access model has been reviewed. If the web/mobile clients need direct access, decide the intended ingress/authentication architecture first.

Do not use production database credentials for initial smoke tests. Prefer a separate test database and test Supabase bucket. Do not run SQL migrations automatically during container startup.

## Required Cloud Run environment configuration

Use the names in `.env.example` as a checklist. Store credentials in Secret Manager and attach them to the service as secrets rather than writing secret values into source code, Docker build arguments, or Git.

Required at application startup based on current code:

- `DB_MODE=cloud`
- `CLOUD_DB_USER`, `CLOUD_DB_PASSWORD`, `CLOUD_DB_HOST`, `CLOUD_DB_NAME`
- `SUPABASE_URL`, `SUPABASE_SECRET_KEY`

Feature-dependent integrations:

- Gemini: `GEMINI_API_KEY`
- Email OTP/password reset: SMTP variables and `AUTH_OTP_PEPPER`
- Live search: `TAVILY_API_KEY`
- Speech: `SARVAM_API_KEY`
- Payments: Razorpay variables

Set `SESSION_COOKIE_SECURE=true` for HTTPS. Review cookie SameSite/domain and CORS behavior before production use. Current CORS configuration allows the Capacitor origin `https://localhost`; it does not yet establish a Cloud Run web-origin allowlist.

## Android URL configuration

The current frontend JavaScript sends native Android requests to the existing Render URL. Therefore, a Cloud Run web deployment alone will not switch the installed APK to Cloud Run.

Keep Render as the current default. For Cloud Run testing, introduce a deliberate, separate Android/API base URL setting and build a separate test APK. Do not replace the production URL or publish an APK until Cloud Run health, login, document upload, assistant, calendar, memory, and account flows have been tested.

## Known items to resolve before production cutover

- Current `requirements.txt` uses unpinned dependencies. Pin and test a compatible dependency set before relying on reproducible production builds.
- Confirm Python 3.13 compatibility for every dependency in a clean container build.
- Review CORS and secure session-cookie behavior for the chosen web origin and Android WebView.
- Confirm all required database migrations have been applied to the intended test database; do not migrate the existing production Neon database as part of preparation.
- Confirm Gemini requests are supported from the selected Cloud Run region. A new hosting region is not a guaranteed fix for provider location restrictions.
- Confirm Cloud Run IAM/public access design before exposing any endpoint.
- Configure budgets and alerts before enabling billable resources.

## Safety boundary

This branch contains deployment preparation only. It does not change `main`, deploy a service, enable billing, alter Render, modify Neon data, or change the currently published Android app.
