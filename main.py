import os
from contextlib import asynccontextmanager
from typing import AsyncIterator, Generator

import uvicorn
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    func,
    inspect,
    text,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker


# آدرس اتصال باید در تنظیمات Environment Variables لیارا با نام DATABASE_URL باشد.
DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError(
        "متغیر محیطی DATABASE_URL تنظیم نشده است. "
        "آدرس اتصال دیتابیس را در تنظیمات محیطی برنامه در لیارا اضافه کنید."
    )

# بعضی سرویس‌ها آدرس را با postgres:// می‌دهند؛ SQLAlchemy به postgresql:// نیاز دارد.
# درایور psycopg (نسخه 3) که در requirements.txt با psycopg[binary] نصب شده،
# درایور پیش‌فرض postgresql:// در SQLAlchemy است؛ پس نیازی به +psycopg2 نیست.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

# برای اتصال‌های امن یا سرویس‌های دارای pooler، پارامترهای اضافی URL حفظ می‌شوند.
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=300,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)

Base = declarative_base()

app = FastAPI(
    title="Teacher Backend",
    description="API پایه برای سامانه آموزشی",
    version="1.0.0",
)


# -------------------------
# مدل‌های دیتابیس
# -------------------------


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=True)
    phone = Column(String(30), unique=True, index=True, nullable=True)
    email = Column(String(255), unique=True, index=True, nullable=True)
    role = Column(String(30), nullable=False, default="student")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    attempts = relationship("Attempt", back_populates="user")
    subscriptions = relationship("Subscription", back_populates="user")


class Grade(Base):
    __tablename__ = "grades"

    id = Column(Integer, primary_key=True, index=True)
    number = Column(Integer, unique=True, nullable=False, index=True)
    title = Column(String(100), nullable=False)

    subjects = relationship("Subject", back_populates="grade")


class Subject(Base):
    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint("grade_id", "title", name="uq_subject_grade_title"),
    )

    id = Column(Integer, primary_key=True, index=True)
    grade_id = Column(Integer, ForeignKey("grades.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(150), nullable=False)

    grade = relationship("Grade", back_populates="subjects")
    books = relationship("Book", back_populates="chapters")


class Book(Base):
    __tablename__ = "books"
    __table_args__ = (
        UniqueConstraint("subject_id", "title", name="uq_book_subject_title"),
    )

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False)
    academic_year = Column(String(30), nullable=True)
    source_name = Column(String(255), nullable=True)

    subject = relationship("Subject", back_populates="books")
    chapters = relationship("Chapter", back_populates="book")


class Chapter(Base):
    __tablename__ = "chapters"
    __table_args__ = (
        UniqueConstraint("book_id", "number", name="uq_chapter_book_number"),
    )

    id = Column(Integer, primary_key=True, index=True)
    book_id = Column(Integer, ForeignKey("books.id", ondelete="CASCADE"), nullable=False)
    number = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)

    book = relationship("Book", back_populates="subject")
    concepts = relationship("Concept", back_populates="chapter")


class Concept(Base):
    __tablename__ = "concepts"

    id = Column(Integer, primary_key=True, index=True)
    chapter_id = Column(Integer, ForeignKey("chapters.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)

    chapter = relationship("Chapter", back_populates="concepts")
    passages = relationship("SourcePassage", back_populates="concept")
    questions = relationship("Question", back_populates="concept")


class SourcePassage(Base):
    """
    بخش‌های محتوایی‌ای که خود مدیر سامانه وارد می‌کند.
    این جدول می‌تواند متن درس، توضیح، مثال یا پاسخ مرجع را نگه دارد.
    """

    __tablename__ = "source_passages"

    id = Column(Integer, primary_key=True, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), nullable=True)
    content = Column(Text, nullable=False)
    source_reference = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    concept = relationship("Concept", back_populates="passages")


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, index=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True)
    question_type = Column(String(30), nullable=False, default="short_answer")
    prompt = Column(Text, nullable=False)
    choices_json = Column(Text, nullable=True)
    answer_key = Column(Text, nullable=True)
    explanation = Column(Text, nullable=True)
    difficulty = Column(Integer, nullable=False, default=1)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    concept = relationship("Concept", back_populates="questions")
    attempts = relationship("Attempt", back_populates="question")


class Attempt(Base):
    __tablename__ = "attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    answer_text = Column(Text, nullable=True)
    is_correct = Column(Boolean, nullable=True)
    score = Column(Integer, nullable=True)
    feedback = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user = relationship("User", back_populates="attempts")
    question = relationship("Question", back_populates="attempts")


class Mastery(Base):
    __tablename__ = "mastery"
    __table_args__ = (
        UniqueConstraint("user_id", "concept_id", name="uq_mastery_user_concept"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False)
    score = Column(Integer, nullable=False, default=0)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Subscription(Base):
    __tablename__ = "subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    plan_name = Column(String(100), nullable=False, default="free")
    status = Column(String(30), nullable=False, default="active")
    starts_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user = relationship("User", back_populates="subscriptions")


class AIUsage(Base):
    __tablename__ = "ai_usages"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    operation = Column(String(100), nullable=False)
    model_name = Column(String(100), nullable=True)
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    estimated_cost = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# -------------------------
# اتصال دیتابیس و ساخت جدول‌ها
# -------------------------


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def initialize_database() -> None:
    """
    جدول‌های تعریف‌شده را می‌سازد و پایه‌های ۱ تا ۱۲ را اضافه می‌کند.
    اجرای دوباره این تابع پایه تکراری ایجاد نمی‌کند.
    """
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        for number in range(1, 13):
            existing_grade = (
                db.query(Grade)
                .filter(Grade.number == number)
                .first()
            )

            if existing_grade is None:
                db.add(
                    Grade(
                        number=number,
                        title=f"پایه {number}",
                    )
                )

        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # initialize_database در پایین فایل تعریف شده و هنگام اجرا در دسترس است.
    initialize_database()
    yield


app.router.lifespan_context = lifespan


# -------------------------
# مسیرهای API
# -------------------------


@app.get("/")
def root() -> dict:
    return {"message": "Backend is running on Liara"}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/db-test")
def db_test(db: Session = Depends(get_db)) -> dict:
    try:
        result = db.execute(text("SELECT 1")).scalar_one()
        version = db.execute(text("SELECT version()")).scalar_one()

        return {
            "database": "ok",
            "result": result,
            "postgres_version": version,
        }
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Database test failed: {str(exc)}",
        ) from exc


@app.get("/grades")
def list_grades(db: Session = Depends(get_db)) -> list[dict]:
    grades = db.query(Grade).order_by(Grade.number.asc()).all()

    return [
        {
            "id": grade.id,
            "number": grade.number,
            "title": grade.title,
        }
        for grade in grades
    ]


@app.get("/tables")
def list_tables() -> dict:
    try:
        table_names = inspect(engine).get_table_names()
        return {"tables": sorted(table_names)}
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Could not read database tables: {str(exc)}",
        ) from exc


# -------------------------
# اجرای مستقیم با python main.py (دقیقاً همان چیزی که لیارا اجرا می‌کند)
# -------------------------

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
