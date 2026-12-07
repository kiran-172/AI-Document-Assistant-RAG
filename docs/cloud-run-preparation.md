# KiranAI — Cloud Run test preparation

## Scope and safety
This branch combines the opt-in Cohere text-generation adapter with a Cloud Run container definition. It is preparation only. It does not deploy Cloud Run, enable billing, modify the main branch, alter Render, change Neon data, or update the Android app.

## Application
- FastAPI: `backend.main:app`
- Web frontend: `frontend/`, mounted at `/app`
- PostgreSQL with pgvector: configured through `DB_MODE=cloud` and `CLOUD_DB_*`
- PDF storage: Supabase Storage
- Text generation: `AI_PROVIDER=cohere` selects Cohere; default remains Gemini
- Embeddings and semantic retrieval: still use Gemini's existing embedding model and 768-dimensional vectors

## Cohere RAG test path
Set both `AI_PROVIDER=cohere` and `EMBEDDING_PROVIDER=cohere` to use Cohere for generation and embeddings. The Cohere embedding path uses `embed-v5.0-fast` with 768 output dimensions and the `search_document` / `search_query` input types. Cohere vectors are stored in the separate `document_chunks_cohere` table created by migration `008_cohere_embedding_store.sql`. The original Gemini `document_chunks` table is not rewritten or queried by the Cohere search path. Existing documents must be uploaded again in the isolated test environment to populate the Cohere table. Never copy Gemini vectors into the Cohere table. This code path still requires integration testing against a disposable test database and test Supabase bucket.

## No-billing preparation
The Dockerfile and environment template can be reviewed without creating Google Cloud resources. The local Docker build instructions are optional; Docker is not required for the eventual Cloud Run source deployment path. No Cloud Run service or Artifact Registry repository is created by this branch.

## Before any paid cloud deployment
1. Complete code review and automated tests, including auth, chat, upload, document Q&A, memory, calendar and subscriptions.
2. Resolve the embedding/retrieval provider mismatch using a separate test vector store.
3. Use a separate test PostgreSQL database and separate Supabase test project/bucket. Do not point initial tests at production Neon/Supabase.
4. Verify required migrations against the test database. Never run migrations automatically at container startup.
5. Pin and test dependency versions and build the container in a clean environment.
6. Decide Cloud Run ingress/authentication. The current browser and Android clients need a deliberate access design; do not expose the service publicly without review.
7. Configure budgets and alerts before a billing-enabled deployment.
8. Build a separate Android test variant with the Cloud Run API base URL. Existing frontend code still targets the current Render URL for native Android requests; do not silently replace it.

## Required configuration
See `.env.example`. Store real credentials in Secret Manager, never Git. Required startup configuration currently includes cloud database variables and Supabase credentials because these modules initialize during app import. AI features additionally need the appropriate provider key; the existing embedding pipeline still needs `GEMINI_API_KEY`.

## Automated checks
A GitHub Actions workflow was added to run the Cohere generation and embedding unit tests on pushes to this branch. The latest commit has not yet appeared in the workflow-run listing, so do not treat CI as passed until a completed run is visible.

## Deployment status
Not deployed. Billing is not enabled. No paid resources have been created.
