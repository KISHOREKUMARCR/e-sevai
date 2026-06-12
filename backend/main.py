"""PAN e-Service Portal — FastAPI backend.

Run:  uvicorn main:app --reload --port 8000
Then open http://localhost:8000
"""
import json
import os
import shutil
import uuid
from datetime import datetime
from typing import Optional

from fastapi import (FastAPI, Depends, HTTPException, UploadFile, File, Form)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

import models
from database import Base, engine, get_db
from auth import (hash_password, verify_password, create_token,
                  get_current_user, require_admin)
from email_utils import (notify_admin_payment, notify_client_correction,
                         notify_client_card_ready)

# ---------------------------------------------------------------- setup
Base.metadata.create_all(bind=engine)

# lightweight migration: add new columns if the table pre-exists without them
from sqlalchemy import text as _sql
with engine.connect() as _c:
    for col, ddl in [("remarks", "TEXT"), ("card_path", "VARCHAR(255)")]:
        try:
            _c.execute(_sql(f"ALTER TABLE applications ADD COLUMN {col} {ddl}"))
            _c.commit()
        except Exception:
            pass  # column already exists

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
for _d in ("photos", "screenshots", "documents", "cards"):
    os.makedirs(os.path.join(UPLOAD_DIR, _d), exist_ok=True)

app = FastAPI(title="PAN e-Service Portal")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"], allow_credentials=True)

DEFAULT_MODULES = [
    ("pan_new", "New PAN Card Application", "Apply for a fresh PAN card (Form 49A).", 107.0),
    ("pan_update", "PAN Card Updation / Correction", "Update name, DOB, address or photo on an existing PAN.", 96.0),
    ("smart_card", "New Smart PAN Card", "Get the new chip-based smart PAN card delivered to your address.", 150.0),
]


@app.on_event("startup")
def seed():
    db = next(get_db())
    # default admin: admin@gmail.com / admin@123
    if not db.query(models.User).filter_by(email="admin@gmail.com").first():
        db.add(models.User(full_name="Administrator", email="admin@gmail.com",
                           password_hash=hash_password("admin@123"), role="admin"))
    for code, name, desc, fee in DEFAULT_MODULES:
        if not db.query(models.Module).filter_by(code=code).first():
            db.add(models.Module(code=code, name=name, description=desc, fee=fee))
    db.commit()
    db.close()


def save_upload(file: UploadFile, folder: str) -> str:
    ext = os.path.splitext(file.filename or "file.png")[1] or ".png"
    fname = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(UPLOAD_DIR, folder, fname)
    with open(path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return f"/uploads/{folder}/{fname}"


# ---------------------------------------------------------------- schemas
class RegisterIn(BaseModel):
    full_name: str
    email: EmailStr
    password: str


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ModuleIn(BaseModel):
    code: str
    name: str
    description: str = ""
    fee: float = 0
    active: bool = True


def user_out(u: models.User):
    return {"id": u.id, "full_name": u.full_name, "email": u.email, "role": u.role,
            "phone": u.phone, "dob": u.dob, "gender": u.gender,
            "father_name": u.father_name, "aadhaar": u.aadhaar,
            "address": u.address, "city": u.city, "state": u.state,
            "pincode": u.pincode, "photo_path": u.photo_path}


# ---------------------------------------------------------------- auth
@app.post("/api/auth/register")
def register(data: RegisterIn, db: Session = Depends(get_db)):
    if db.query(models.User).filter_by(email=data.email.lower()).first():
        raise HTTPException(400, "An account with this email already exists.")
    if len(data.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters.")
    user = models.User(full_name=data.full_name.strip(), email=data.email.lower(),
                       password_hash=hash_password(data.password))
    db.add(user)
    db.commit()
    return {"message": "Registration successful. You can now log in."}


@app.post("/api/auth/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.query(models.User).filter_by(email=data.email.lower()).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password.")
    return {"token": create_token(user), "role": user.role, "user": user_out(user)}


@app.get("/api/auth/me")
def me(user: models.User = Depends(get_current_user)):
    return user_out(user)


# ---------------------------------------------------------------- profile (client + admin)
@app.put("/api/profile")
def update_profile(
    full_name: str = Form(...), phone: str = Form(""), dob: str = Form(""),
    gender: str = Form(""), father_name: str = Form(""), aadhaar: str = Form(""),
    address: str = Form(""), city: str = Form(""), state: str = Form(""),
    pincode: str = Form(""), password: str = Form(""),
    photo: Optional[UploadFile] = File(None),
    user: models.User = Depends(get_current_user), db: Session = Depends(get_db),
):
    u = db.query(models.User).get(user.id)
    u.full_name, u.phone, u.dob, u.gender = full_name, phone, dob, gender
    u.father_name, u.aadhaar, u.address = father_name, aadhaar, address
    u.city, u.state, u.pincode = city, state, pincode
    if password:
        if len(password) < 6:
            raise HTTPException(400, "New password must be at least 6 characters.")
        u.password_hash = hash_password(password)
    if photo and photo.filename:
        u.photo_path = save_upload(photo, "photos")
    db.commit()
    return {"message": "Profile updated.", "user": user_out(u)}


# ---------------------------------------------------------------- modules
@app.get("/api/modules")
def list_modules(db: Session = Depends(get_db)):
    mods = db.query(models.Module).filter_by(active=True).all()
    return [{"id": m.id, "code": m.code, "name": m.name,
             "description": m.description, "fee": m.fee} for m in mods]


# ---------------------------------------------------------------- applications
DOC_TYPES = ["aadhaar", "photo", "signature", "bank_proof"]
ALLOWED_DOC_EXT = {".png", ".jpg", ".jpeg", ".webp", ".pdf"}


def _check_ext(file: UploadFile, what: str):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_DOC_EXT:
        raise HTTPException(400, f"{what}: only PNG, JPG, WEBP or PDF files are allowed.")


@app.post("/api/applications")
def create_application(
    module_id: int = Form(...),
    form_data: str = Form("{}"),
    aadhaar: Optional[UploadFile] = File(None),
    photo: Optional[UploadFile] = File(None),
    signature: Optional[UploadFile] = File(None),
    bank_proof: Optional[UploadFile] = File(None),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    module = db.query(models.Module).get(module_id)
    if not module or not module.active:
        raise HTTPException(404, "Service not available.")
    if not (aadhaar and aadhaar.filename):
        raise HTTPException(400, "Aadhaar card upload is required.")
    if not (photo and photo.filename):
        raise HTTPException(400, "Passport-size photo upload is required.")
    appn = models.Application(user_id=user.id, module_id=module.id,
                              form_data=form_data, status="payment_pending")
    db.add(appn)
    db.flush()
    for doc_type, f in [("aadhaar", aadhaar), ("photo", photo),
                        ("signature", signature), ("bank_proof", bank_proof)]:
        if f and f.filename:
            _check_ext(f, doc_type)
            db.add(models.Document(application_id=appn.id, doc_type=doc_type,
                                   file_path=save_upload(f, "documents")))
    db.commit()
    db.refresh(appn)
    return {"message": "Application submitted. Please complete the payment.",
            "application_id": appn.id, "fee": module.fee, "service": module.name}


@app.post("/api/applications/{app_id}/reupload")
def reupload_documents(
    app_id: int,
    aadhaar: Optional[UploadFile] = File(None),
    photo: Optional[UploadFile] = File(None),
    signature: Optional[UploadFile] = File(None),
    bank_proof: Optional[UploadFile] = File(None),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Client re-uploads documents after admin requested a correction."""
    appn = db.query(models.Application).filter_by(id=app_id, user_id=user.id).first()
    if not appn:
        raise HTTPException(404, "Application not found.")
    uploaded = []
    for doc_type, f in [("aadhaar", aadhaar), ("photo", photo),
                        ("signature", signature), ("bank_proof", bank_proof)]:
        if f and f.filename:
            _check_ext(f, doc_type)
            path = save_upload(f, "documents")
            existing = (db.query(models.Document)
                        .filter_by(application_id=appn.id, doc_type=doc_type).first())
            if existing:
                existing.file_path = path
                existing.uploaded_at = datetime.utcnow()
            else:
                db.add(models.Document(application_id=appn.id, doc_type=doc_type, file_path=path))
            uploaded.append(doc_type)
    if not uploaded:
        raise HTTPException(400, "Choose at least one file to upload.")
    if appn.status == "needs_correction":
        appn.status = "in_process" if (appn.payment and appn.payment.status == "approved") else appn.status
        appn.remarks = (appn.remarks or "") + "  [Client re-uploaded: " + ", ".join(uploaded) + "]"
    db.commit()
    return {"message": "Documents re-uploaded: " + ", ".join(uploaded) + ". The admin will review them again."}


@app.get("/api/applications/my")
def my_applications(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    apps = (db.query(models.Application).filter_by(user_id=user.id)
            .order_by(models.Application.id.desc()).all())
    out = []
    for a in apps:
        out.append({"id": a.id, "service": a.module.name, "fee": a.module.fee,
                    "status": a.status,
                    "remarks": a.remarks,
                    "card": a.card_path,
                    "payment_status": a.payment.status if a.payment else None,
                    "created_at": a.created_at.strftime("%d-%m-%Y %H:%M") if a.created_at else ""})
    return out


# ---------------------------------------------------------------- payments (client)
@app.post("/api/payments")
def submit_payment(application_id: int = Form(...),
                   screenshot: Optional[UploadFile] = File(None),
                   user: models.User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    appn = db.query(models.Application).filter_by(id=application_id, user_id=user.id).first()
    if not appn:
        raise HTTPException(404, "Application not found.")
    if appn.payment:
        raise HTTPException(400, "Payment already submitted for this application.")
    shot = save_upload(screenshot, "screenshots") if (screenshot and screenshot.filename) else None
    pay = models.Payment(user_id=user.id, application_id=appn.id,
                         amount=appn.module.fee, screenshot_path=shot)
    appn.status = "paid"
    db.add(pay)
    db.commit()
    db.refresh(pay)
    notify_admin_payment(user.full_name, user.email, pay.amount, appn.module.name, pay.id)
    return {"message": "Payment marked as done. Admin has been notified by email and will verify it shortly."}


# ---------------------------------------------------------------- admin: modules
@app.get("/api/admin/modules")
def admin_modules(admin: models.User = Depends(require_admin), db: Session = Depends(get_db)):
    return [{"id": m.id, "code": m.code, "name": m.name, "description": m.description,
             "fee": m.fee, "active": m.active} for m in db.query(models.Module).all()]


@app.post("/api/admin/modules")
def add_module(data: ModuleIn, admin: models.User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(models.Module).filter_by(code=data.code).first():
        raise HTTPException(400, "A module with this code already exists.")
    m = models.Module(**data.dict())
    db.add(m)
    db.commit()
    return {"message": "Module added."}


@app.put("/api/admin/modules/{mid}")
def update_module(mid: int, data: ModuleIn, admin: models.User = Depends(require_admin),
                  db: Session = Depends(get_db)):
    m = db.query(models.Module).get(mid)
    if not m:
        raise HTTPException(404, "Module not found.")
    m.code, m.name, m.description, m.fee, m.active = (data.code, data.name,
                                                      data.description, data.fee, data.active)
    db.commit()
    return {"message": "Module updated."}


@app.delete("/api/admin/modules/{mid}")
def delete_module(mid: int, admin: models.User = Depends(require_admin), db: Session = Depends(get_db)):
    m = db.query(models.Module).get(mid)
    if not m:
        raise HTTPException(404, "Module not found.")
    if m.applications:
        m.active = False
        db.commit()
        return {"message": "Module has applications, so it was deactivated instead of deleted."}
    db.delete(m)
    db.commit()
    return {"message": "Module deleted."}


# ---------------------------------------------------------------- admin: payments
@app.get("/api/admin/payments")
def admin_payments(admin: models.User = Depends(require_admin), db: Session = Depends(get_db)):
    pays = db.query(models.Payment).order_by(models.Payment.id.desc()).all()
    return [{"id": p.id, "application_id": p.application_id,
             "user": p.user.full_name, "email": p.user.email,
             "service": p.application.module.name, "amount": p.amount,
             "method": p.method, "status": p.status,
             "screenshot": p.screenshot_path,
             "created_at": p.created_at.strftime("%d-%m-%Y %H:%M") if p.created_at else ""}
            for p in pays]


@app.put("/api/admin/payments/{pid}/{action}")
def review_payment(pid: int, action: str, admin: models.User = Depends(require_admin),
                   db: Session = Depends(get_db)):
    if action not in ("approve", "reject"):
        raise HTTPException(400, "Action must be approve or reject.")
    p = db.query(models.Payment).get(pid)
    if not p:
        raise HTTPException(404, "Payment not found.")
    p.status = "approved" if action == "approve" else "rejected"
    p.reviewed_at = datetime.utcnow()
    # payment approved -> application goes in process; admin still has to
    # review documents and upload the final card to complete it.
    p.application.status = "in_process" if action == "approve" else "rejected"
    db.commit()
    if action == "approve":
        return {"message": "Payment approved. Now review the application documents and upload the card to complete it."}
    return {"message": "Payment rejected."}


# ---------------------------------------------------------------- admin: application review
def _app_detail(a: models.Application):
    try:
        form = json.loads(a.form_data or "{}")
    except Exception:
        form = {}
    return {
        "id": a.id, "status": a.status, "remarks": a.remarks,
        "card": a.card_path,
        "created_at": a.created_at.strftime("%d-%m-%Y %H:%M") if a.created_at else "",
        "service": {"name": a.module.name, "code": a.module.code, "fee": a.module.fee},
        "user": {"name": a.user.full_name, "email": a.user.email,
                 "phone": a.user.phone, "photo": a.user.photo_path},
        "form_data": form,
        "documents": [{"id": d.id, "doc_type": d.doc_type, "file_path": d.file_path,
                       "is_pdf": d.file_path.lower().endswith(".pdf"),
                       "uploaded_at": d.uploaded_at.strftime("%d-%m-%Y %H:%M") if d.uploaded_at else ""}
                      for d in a.documents],
        "payment": ({"id": a.payment.id, "amount": a.payment.amount,
                     "status": a.payment.status, "screenshot": a.payment.screenshot_path}
                    if a.payment else None),
    }


@app.get("/api/admin/applications")
def admin_applications(admin: models.User = Depends(require_admin), db: Session = Depends(get_db)):
    apps = db.query(models.Application).order_by(models.Application.id.desc()).all()
    return [{"id": a.id, "user": a.user.full_name, "service": a.module.name,
             "status": a.status, "has_card": bool(a.card_path),
             "payment_status": a.payment.status if a.payment else None,
             "docs": len(a.documents),
             "created_at": a.created_at.strftime("%d-%m-%Y %H:%M") if a.created_at else ""}
            for a in apps]


@app.get("/api/admin/applications/{app_id}")
def admin_application_detail(app_id: int, admin: models.User = Depends(require_admin),
                             db: Session = Depends(get_db)):
    a = db.query(models.Application).get(app_id)
    if not a:
        raise HTTPException(404, "Application not found.")
    return _app_detail(a)


@app.put("/api/admin/applications/{app_id}/remark")
def send_remark(app_id: int, payload: dict, admin: models.User = Depends(require_admin),
                db: Session = Depends(get_db)):
    """Send a correction / intimation message to the client
    (e.g. 'Aadhaar image not clear — retake and upload again')."""
    a = db.query(models.Application).get(app_id)
    if not a:
        raise HTTPException(404, "Application not found.")
    message = (payload.get("message") or "").strip()
    if not message:
        raise HTTPException(400, "Message cannot be empty.")
    a.remarks = message
    a.status = "needs_correction"
    db.commit()
    notify_client_correction(a.user.email, a.user.full_name, a.module.name, a.id, message)
    return {"message": "Correction message sent to the client (and emailed)."}


@app.post("/api/admin/applications/{app_id}/card")
def upload_card(app_id: int, card: UploadFile = File(...),
                admin: models.User = Depends(require_admin), db: Session = Depends(get_db)):
    """After payment approval, admin uploads the final PAN/Smart card (PNG or PDF)."""
    a = db.query(models.Application).get(app_id)
    if not a:
        raise HTTPException(404, "Application not found.")
    if not a.payment or a.payment.status != "approved":
        raise HTTPException(400, "Approve the payment before uploading the card.")
    ext = os.path.splitext(card.filename or "")[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".pdf"):
        raise HTTPException(400, "Card must be a PNG, JPG or PDF file.")
    a.card_path = save_upload(card, "cards")
    a.status = "completed"
    db.commit()
    notify_client_card_ready(a.user.email, a.user.full_name, a.module.name, a.id)
    return {"message": "Card uploaded. Application marked completed and the client was notified."}


@app.get("/api/admin/stats")
def admin_stats(admin: models.User = Depends(require_admin), db: Session = Depends(get_db)):
    pays = db.query(models.Payment)
    return {
        "clients": db.query(models.User).filter_by(role="client").count(),
        "applications": db.query(models.Application).count(),
        "pending_payments": pays.filter_by(status="pending").count(),
        "approved_amount": sum(p.amount for p in pays.filter_by(status="approved").all()),
    }


# ---------------------------------------------------------------- static
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


@app.get("/client")
def client_page():
    return FileResponse(os.path.join(FRONTEND_DIR, "client.html"))


@app.get("/admin")
def admin_page():
    return FileResponse(os.path.join(FRONTEND_DIR, "admin.html"))
