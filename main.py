from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine
from app.config import settings
from app.routers import auth, documents, ai, billing

# Creates tables on first run. Fine for SQLite / early development;
# switch to a migration tool (Alembic) once the schema stabilizes.
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Classic CV Builder API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(ai.router)
app.include_router(billing.router)


@app.get("/")
def health():
    return {"status": "ok", "service": "classic-cv-builder-api"}
