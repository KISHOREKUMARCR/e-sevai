from sqlalchemy import (Column, Integer, String, Text, Float, Boolean,
                        DateTime, ForeignKey, func)
from sqlalchemy.orm import relationship
from database import Base


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    email = Column(String(120), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="client")          # 'admin' | 'client'
    phone = Column(String(20))
    dob = Column(String(20))
    gender = Column(String(20))
    father_name = Column(String(120))
    aadhaar = Column(String(20))
    address = Column(Text)
    city = Column(String(80))
    state = Column(String(80))
    pincode = Column(String(10))
    photo_path = Column(String(255))
    created_at = Column(DateTime, server_default=func.now())

    applications = relationship("Application", back_populates="user")
    payments = relationship("Payment", back_populates="user")


class Module(Base):
    __tablename__ = "modules"
    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), unique=True, nullable=False)   # pan_new / pan_update / smart_card
    name = Column(String(120), nullable=False)
    description = Column(Text)
    fee = Column(Float, default=0.0)
    active = Column(Boolean, default=True)

    applications = relationship("Application", back_populates="module")


class Application(Base):
    __tablename__ = "applications"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    module_id = Column(Integer, ForeignKey("modules.id"), nullable=False)
    form_data = Column(Text)                                  # JSON string of service form
    status = Column(String(30), default="submitted")          # payment_pending / paid / in_process / needs_correction / completed / rejected
    remarks = Column(Text)                                    # admin correction / intimation message
    card_path = Column(String(255))                           # final PAN/Smart card file uploaded by admin
    created_at = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="applications")
    module = relationship("Module", back_populates="applications")
    payment = relationship("Payment", back_populates="application", uselist=False)
    documents = relationship("Document", back_populates="application",
                             cascade="all, delete-orphan")


class Document(Base):
    """Client-uploaded supporting documents (Aadhaar, photo, signature, bank proof...)."""
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True, index=True)
    application_id = Column(Integer, ForeignKey("applications.id"), nullable=False)
    doc_type = Column(String(40), nullable=False)             # aadhaar / photo / signature / bank_proof
    file_path = Column(String(255), nullable=False)
    uploaded_at = Column(DateTime, server_default=func.now())

    application = relationship("Application", back_populates="documents")


class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    application_id = Column(Integer, ForeignKey("applications.id"), nullable=False)
    amount = Column(Float, nullable=False)
    method = Column(String(40), default="Google Pay")
    screenshot_path = Column(String(255))
    status = Column(String(20), default="pending")            # pending / approved / rejected
    created_at = Column(DateTime, server_default=func.now())
    reviewed_at = Column(DateTime)

    user = relationship("User", back_populates="payments")
    application = relationship("Application", back_populates="payment")
