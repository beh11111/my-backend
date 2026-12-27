import os
from datetime import datetime

from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime,
    ForeignKey, Float, UniqueConstraint, JSON, create_engine
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship
from sqlalchemy.exc import IntegrityError

# ---------------- DATABASE ----------------

DATABASE_URL = os.getenv("DATABASE_URL", "")

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# ---------------- MODELS ----------------

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    phone = Column(String(20), unique=True, index=True, nullable=False)
    name = Column(String(100), nullable=True)
    grade_level = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    attempts = relationship("Attempt", back_populates="user")


class Grade(Base):
    __tablename__ = "grades"

    id = Column(Integer, primary_key=True, index=True)
    number = Column(Integer, unique=True, nullable=False)
    title = Column(String(50), nullable=False)

    books = relationship("Book", back_populates="grade")


class Subject(Base):
    __tablename__ = "subjects"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(100), unique=True, nullable=False)
    slug = Column(String(100), unique=True, nullable=False)

    books = relationship("Book", back_populates="subject")


class Book(Base):
    __tablename__ = "books"
    __table_args__ = (UniqueConstraint("grade_id", "subject_id", name="uq_book_grade_subject"),)

    id = Column(Integer, primary_key=True, index=True)
    grade_id = Column(Integer, ForeignKey("grades.id"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id"), nullable=False)
    title = Column(String(200), nullable=False)

    grade = relationship("Grade", back_populates="books")
    subject = relationship("Subject", back_populates="books")
    chapters = relationship("Chapter", back_populates="book")


class Chapter(Base):
    __tablename__ = "chapters"

    id = Column(Integer, primary_key=True, index=True)
    book_id = Column(Integer, ForeignKey("books.id"), nullable=False)
    title = Column(String(200), nullable=False)
    order_index = Column(Integer, default=1)

    book = relationship("Book", back_populates="chapters")
    concepts = relationship("Concept", back_populates="chapter")
    passages = relationship("SourcePassage", back_populates="chapter")
    questions = relationship("Question", back_populates="chapter")


class Concept(Base):
    __tablename__ = "concepts"

    id = Column(Integer, primary_key=True, index=True)
    chapter_id = Column(Integer, ForeignKey("chapters.id"), nullable=False)
    title = Column(String(200), nullable=False)
    slug = Column(String(200), nullable=False)
    order_index = Column(Integer, default=1)

    chapter = relationship("Chapter", back_populates="concepts")
    questions = relationship("Question", back_populates="concept")
    mastery = relationship("Mastery", back_populates="concept")


class SourcePassage(Base):
    """
    قطعه‌های درس از بانک خودت.
    AI فقط مجاز است از همین متن‌ها سؤال بسازد و توضیح بدهد.
    """
    __tablename__ = "source_passages"

    id = Column(Integer, primary_key=True, index=True)
    chapter_id = Column(Integer, ForeignKey("chapters.id"), nullable=False)
    concept_id = Column(Integer, ForeignKey("concepts.id"), nullable=True)
    title = Column(String(200), nullable=False)
    body_text = Column(Text, nullable=False)
    source_note = Column(String(300), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    chapter = relationship("Chapter", back_populates="passages")
    questions = relationship("Question", back_populates="source_passage")


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, index=True)
    chapter_id = Column(Integer, ForeignKey("chapters.id"), nullable=False)
    concept_id = Column(Integer, ForeignKey("concepts.id"), nullable=False)
    source_passage_id = Column(Integer, ForeignKey("source_passages.id"), nullable=True)

    type = Column(String(30), nullable=False)  # choice | descriptive | dictation
    difficulty = Column(Integer, default=1)    # 1 تا 5
    stem = Column(Text, nullable=False)

    options = Column(JSON, nullable=True)          # برای تستی: ["...", "..."]
    correct_answer = Column(JSON, nullable=True)   # جواب مرجع از بانک تو
    explanation = Column(Text, nullable=True)

    source = Column(String(30), default="manual")  # manual | ai
    status = Column(String(30), default="draft")   # draft | published

    created_at = Column(DateTime, default=datetime.utcnow)

    chapter = relationship("Chapter", back_populates="questions")
    concept = relationship("Concept", back_populates="questions")
    source_passage = relationship("SourcePassage", back_populates="questions")
    attempts = relationship("Attempt", back_populates="question")


class Attempt(Base):
    __tablename__ = "attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)

    user_answer = Column(JSON, nullable=True)
    is_correct = Column(Boolean, nullable=True)
    score = Column(Float, nullable=True)
    concept_error = Column(String(300), nullable=True)
    time_spent_sec = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="attempts")
    question = relationship("Question", back_populates="attempts")


class Mastery(Base):
    __tablename__ = "mastery"
    __table_args__ = (UniqueConstraint("user_id", "concept_id", name="uq_user_concept"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    concept_id = Column(Integer, ForeignKey("concepts.id"), nullable=False)

    score = Column(Float, default=50)  # 0 تا 100
    attempts_count = Column(Integer, default=0)
    correct_count = Column(Integer, default=0)
    last_seen_at = Column(DateTime, default=datetime.utcnow)

    concept = relationship("Concept", back_populates="mastery")


class Subscription(Base):
    __tablename__ = "subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    plan = Column(String(50), nullable=False)
    status = Column(String(30), default="pending")  # pending | active | expired
    gateway = Column(String(50), nullable=True)
    gateway_ref = Column(String(200), nullable=True)
    started_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class AiUsage(Base):
    __tablename__ = "ai_usages"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    feature = Column(String(50), nullable=False)  # generate | grade | hint | dictation
    model = Column(String(100), nullable=True)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    cost_estimate = Column(Float, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

# ---------------- APP ----------------

app = FastAPI(title="Teacher Backend")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        # پایه‌های ۱ تا ۱۲
        for n in range(1, 13):
            exists = db.query(Grade).filter(Grade.number == n).first()
            if not exists:
                db.add(Grade(number=n, title=f"پایه {n}"))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.on_event("startup")
def on_startup():
    init_db()


@app.get("/")
def home():
    return {"message": "Backend is running on Liara"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/db-test")
def db_test():
    try:
        db = SessionLocal()
        db.execute("SELECT 1")
        db.close()
        return {"database": "ok", "result": 1}
    except Exception as e:
        return {"database": "error", "detail": str(e)}


@app.get("/grades")
def list_grades(db: Session = Depends(get_db)):
    grades = db.query(Grade).order_by(Grade.number).all()
    return [
        {"id": g.id, "number": g.number, "title": g.title}
        for g in grades
    ]


@app.get("/tables")
def list_tables(db: Session = Depends(get_db)):
    from sqlalchemy import inspect
    inspector = inspect(engine)
    return {"tables": inspector.get_table_names()}


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
