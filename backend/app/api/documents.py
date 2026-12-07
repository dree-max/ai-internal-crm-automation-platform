from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Document
from app.schemas import DocumentOut
from app.security import get_current_user
from app.workflows.engine import event_bus

router = APIRouter(prefix="/api/documents", tags=["documents"], dependencies=[Depends(get_current_user)])


def _get_document_or_404(db: Session, document_id: int) -> Document:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return document


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: int, db: Session = Depends(get_db)) -> Document:
    return _get_document_or_404(db, document_id)


@router.post("/{document_id}/reprocess", response_model=DocumentOut)
def reprocess_document(document_id: int, db: Session = Depends(get_db)) -> Document:
    document = _get_document_or_404(db, document_id)
    if not Path(document.storage_path).exists():
        raise HTTPException(
            status_code=status.HTTP_410_GONE, detail="Stored file is missing; re-upload the document."
        )

    document.status = "processing"
    document.error_message = ""
    db.add(document)
    db.commit()

    event_bus.emit(db, "document.uploaded", lead_id=document.lead_id, payload={"document_id": document.id})
    db.refresh(document)
    return document


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: int, db: Session = Depends(get_db)) -> None:
    document = _get_document_or_404(db, document_id)
    stored = Path(document.storage_path)
    db.delete(document)
    db.commit()
    if stored.exists():
        stored.unlink(missing_ok=True)
