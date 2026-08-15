import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas, auth
from ..database import get_db
from ..config import settings

router = APIRouter(prefix="/documents", tags=["documents"])


def _to_out(doc: models.Document) -> schemas.DocumentOut:
    return schemas.DocumentOut(
        id=doc.id, kind=doc.kind, name=doc.name, data=json.loads(doc.data),
        created_at=doc.created_at, updated_at=doc.updated_at,
    )


@router.get("", response_model=list[schemas.DocumentOut])
def list_documents(user: models.User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    docs = db.query(models.Document).filter(models.Document.owner_id == user.id).all()
    return [_to_out(d) for d in docs]


@router.post("", response_model=schemas.DocumentOut)
def create_document(
    payload: schemas.DocumentIn,
    user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    if not user.is_premium:
        existing_count = (
            db.query(models.Document)
            .filter(models.Document.owner_id == user.id, models.Document.kind == payload.kind)
            .count()
        )
        limit = settings.free_max_cvs if payload.kind == "cv" else settings.free_max_letters
        if existing_count >= limit:
            raise HTTPException(
                status.HTTP_402_PAYMENT_REQUIRED,
                f"Free plan is limited to {limit} {payload.kind}s. Upgrade to Premium for unlimited documents.",
            )

    doc = models.Document(
        owner_id=user.id, kind=payload.kind, name=payload.name,
        data=json.dumps(payload.data),
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return _to_out(doc)


def _get_owned_or_404(doc_id: str, user: models.User, db: Session) -> models.Document:
    doc = db.query(models.Document).filter(
        models.Document.id == doc_id, models.Document.owner_id == user.id
    ).first()
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    return doc


@router.put("/{doc_id}", response_model=schemas.DocumentOut)
def update_document(
    doc_id: str, payload: schemas.DocumentIn,
    user: models.User = Depends(auth.get_current_user), db: Session = Depends(get_db),
):
    doc = _get_owned_or_404(doc_id, user, db)
    doc.name = payload.name
    doc.data = json.dumps(payload.data)
    db.commit()
    db.refresh(doc)
    return _to_out(doc)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    doc_id: str, user: models.User = Depends(auth.get_current_user), db: Session = Depends(get_db),
):
    doc = _get_owned_or_404(doc_id, user, db)
    db.delete(doc)
    db.commit()
