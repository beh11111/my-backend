import os
import json
import random
import secrets
import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from typing import Generator

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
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


DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL تنظیم نشده است")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=300)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

app = FastAPI(title="Teacher Backend", description="API پایه برای سامانه آموزشی", version="1.0.0")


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
    __table_args__ = (UniqueConstraint("grade_id", "title", name="uq_subject_grade_title"),)
    id = Column(Integer, primary_key=True, index=True)
    grade_id = Column(Integer, ForeignKey("grades.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(150), nullable=False)
    grade = relationship("Grade", back_populates="subjects")
    books = relationship("Book", back_populates="subject")


class Book(Base):
    __tablename__ = "books"
    __table_args__ = (UniqueConstraint("subject_id", "title", name="uq_book_subject_title"),)
    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False)
    academic_year = Column(String(30), nullable=True)
    source_name = Column(String(255), nullable=True)
    subject = relationship("Subject", back_populates="books")
    chapters = relationship("Chapter", back_populates="book")


class Chapter(Base):
    __tablename__ = "chapters"
    __table_args__ = (UniqueConstraint("book_id", "number", name="uq_chapter_book_number"),)
    id = Column(Integer, primary_key=True, index=True)
    book_id = Column(Integer, ForeignKey("books.id", ondelete="CASCADE"), nullable=False)
    number = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    book = relationship("Book", back_populates="chapters")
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
    __table_args__ = (UniqueConstraint("user_id", "concept_id", name="uq_mastery_user_concept"),)
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False)
    score = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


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


class OtpCode(Base):
    __tablename__ = "otp_codes"
    id = Column(Integer, primary_key=True, index=True)
    phone = Column(String(30), nullable=False, index=True)
    code = Column(String(10), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def initialize_database() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        for number in range(1, 13):
            if not db.query(Grade).filter(Grade.number == number).first():
                db.add(Grade(number=number, title=f"پایه {number}"))
        db.commit()


@app.on_event("startup")
def on_startup() -> None:
    initialize_database()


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
        return {"database": "ok", "result": result, "postgres_version": version}
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail=f"Database test failed: {exc}") from exc


@app.get("/grades")
def list_grades(db: Session = Depends(get_db)) -> list[dict]:
    grades = db.query(Grade).order_by(Grade.number.asc()).all()
    return [{"id": g.id, "number": g.number, "title": g.title} for g in grades]


@app.get("/tables")
def list_tables() -> dict:
    try:
        return {"tables": sorted(inspect(engine).get_table_names())}
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# -------------------------
# فصل ۱۰ علوم پایه ۶
# -------------------------

@app.get("/seed/science6-ch10")
def seed_science6_ch10(db: Session = Depends(get_db)) -> dict:
    grade = db.query(Grade).filter(Grade.number == 6).first()
    if not grade:
        raise HTTPException(404, "پایه ۶ پیدا نشد")

    subject = db.query(Subject).filter(Subject.grade_id == grade.id, Subject.title == "علوم تجربی").first()
    if not subject:
        subject = Subject(grade_id=grade.id, title="علوم تجربی")
        db.add(subject); db.flush()

    book = db.query(Book).filter(Book.subject_id == subject.id, Book.title == "علوم تجربی ششم").first()
    if not book:
        book = Book(subject_id=subject.id, title="علوم تجربی ششم")
        db.add(book); db.flush()

    chapter = db.query(Chapter).filter(Chapter.book_id == book.id, Chapter.number == 10).first()
    if not chapter:
        chapter = Chapter(book_id=book.id, number=10, title="خیلی کوچک، خیلی بزرگ")
        db.add(chapter); db.flush()

    import json as _json
    demos = [
        ("میکروب‌ها", "میکروب‌ها موجودات بسیار کوچکی هستند که بیشتر آن‌ها با چشم دیده نمی‌شوند. برخی بیماری‌زا و برخی مفیدند؛ مثل باکتری‌هایی که در ساخت ماست و پنیر استفاده می‌شوند.", [
            ("کدام گزینه درباره میکروب‌ها درست‌تر است؟", ["همه میکروب‌ها مضرند", "برخی میکروب‌ها مفید و برخی مضرند", "میکروب‌ها فقط در بدن انسان‌اند", "میکروب‌ها همیشه با چشم دیده می‌شوند"], "1"),
            ("برای مشاهده بیشتر میکروب‌ها از چه وسیله‌ای استفاده می‌شود؟", ["تلسکوپ", "ذره‌بین", "میکروسکوپ", "آینه"], "2"),
            ("کدام مورد از کاربرد مفید باکتری‌هاست؟", ["ایجاد بیماری", "تولید ماست", "پوسیدگی غذا", "آلودگی آب"], "1"),
        ]),
        ("سلول", "سلول کوچک‌ترین واحد سازنده موجودات زنده است. همه موجودات زنده از یک یا چند سلول ساخته شده‌اند و هسته مرکز کنترل سلول است.", [
            ("کوچک‌ترین واحد سازنده موجودات زنده چیست؟", ["بافت", "سلول", "اندام", "دستگاه"], "1"),
            ("کدام بخش سلول نقش مرکز کنترل را دارد؟", ["هسته", "غشا", "سیتوپلاسم", "دیواره"], "0"),
        ]),
    ]
    for concept_title, passage_text, questions in demos:
        concept = db.query(Concept).filter(Concept.chapter_id == chapter.id, Concept.title == concept_title).first()
        if not concept:
            concept = Concept(chapter_id=chapter.id, title=concept_title, description=passage_text)
            db.add(concept); db.flush()
            db.add(SourcePassage(concept_id=concept.id, title=concept_title, content=passage_text))
            for prompt, options, answer in questions:
                db.add(Question(concept_id=concept.id, question_type="choice", prompt=prompt,
                                choices_json=json.dumps(options, ensure_ascii=False), answer_key=answer,
                                difficulty=2, is_active=True))
    db.commit()
    return {"ok": True, "grade": 6, "chapter_number": 10, "chapter": chapter.title}


@app.get("/demo/science6/ch10/questions")
def demo_questions(db: Session = Depends(get_db)) -> list[dict]:
    chapter = db.query(Chapter).filter(Chapter.number == 10).first()
    if not chapter:
        return []
    rows = (db.query(Question).join(Concept).filter(Concept.chapter_id == chapter.id, Question.is_active == True).all())
    return [{"id": q.id, "title": q.prompt,
             "options": json.loads(q.choices_json) if q.choices_json else None,
             "difficulty": q.difficulty, "concept_id": q.concept_id} for q in rows]


# -------------------------
# ورود با OTP پیامکی
# -------------------------

class OtpRequest(BaseModel):
    phone: str

class OtpVerify(BaseModel):
    phone: str
    code: str

def make_token(user_id: int) -> str:
    secret = os.getenv("JWT_SECRET", "dev-secret-change-in-production")
    payload = str(user_id)
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"

def get_user_id_from_token(token: str | None) -> int | None:
    if not token or "." not in token:
        return None
    payload, sig = token.rsplit(".", 1)
    secret = os.getenv("JWT_SECRET", "dev-secret-change-in-production")
    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    if hmac.compare_digest(sig, expected):
        return int(payload)
    return None

@app.post("/auth/request-otp")
def request_otp(payload: OtpRequest, db: Session = Depends(get_db)) -> dict:
    phone = payload.phone.strip()
    if len(phone) < 10:
        raise HTTPException(400, "شماره موبایل معتبر نیست")
    code = f"{random.randint(10000, 99999)}"
    expires = datetime.now(timezone.utc) + timedelta(minutes=5)
    db.add(OtpCode(phone=phone, code=code, expires_at=expires))
    db.commit()
    # TODO: وقتی SMS.ir وصل شد، کد را با پیامک بفرست و این فیلد را از پاسخ حذف کن
    return {"ok": True, "expires_in_sec": 300, "test_code": code}

@app.post("/auth/verify-otp")
def verify_otp(payload: OtpVerify, db: Session = Depends(get_db)) -> dict:
    phone = payload.phone.strip()
    row = (db.query(OtpCode).filter(OtpCode.phone == phone, OtpCode.code == payload.code.strip(), OtpCode.used == False)
           .order_by(OtpCode.id.desc()).first())
    if not row:
        raise HTTPException(400, "کد اشتباه است")
    if row.expires_at < datetime.now(timezone.utc):
        raise HTTPException(400, "کد منقضی شده است")
    row.used = True
    user = db.query(User).filter(User.phone == phone).first()
    if not user:
        user = User(phone=phone, full_name=None)
        db.add(user); db.flush()
    db.commit()
    return {"ok": True, "user_id": user.id, "token": make_token(user.id), "phone": phone}


@app.get("/chapters/{chapter_id}/questions")
def chapter_questions(chapter_id: int, db: Session = Depends(get_db)) -> list[dict]:
    chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if not chapter:
        raise HTTPException(404, "فصل پیدا نشد")
    rows = (db.query(Question).join(Concept).filter(Concept.chapter_id == chapter_id, Question.is_active == True).order_by(Question.id).all())
    return [{"id": q.id, "type": q.question_type, "title": q.prompt, "prompt": q.prompt, "options": json.loads(q.choices_json) if q.choices_json else None, "difficulty": q.difficulty, "concept_id": q.concept_id, "explanation": q.explanation} for q in rows]


@app.get("/chapters")
def list_chapters(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.query(Chapter).order_by(Chapter.id).all()
    return [{"id": c.id, "number": c.number, "title": c.title, "book_id": c.book_id} for c in rows]


@app.get("/view", response_class=HTMLResponse)
def view_page():
    return """<!doctype html><html lang='fa' dir='rtl'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>مشاهده سؤال‌ها</title><style>body{font-family:Tahoma,sans-serif;max-width:760px;margin:16px auto;padding:0 14px}select,button{width:100%;padding:12px;margin:6px 0;font-size:16px}button{background:#157347;color:#fff;border:0;border-radius:8px}.q{border:1px solid #ddd;border-radius:10px;padding:14px;margin:12px 0;background:#fafafa}.opt{margin:4px 0}small{color:#666}</style></head><body><h2>مشاهده سؤال‌های بانک</h2><p>فصل را انتخاب کن:</p><select id='ch' onchange='load()'><option value=''>در حال بارگذاری فصل‌ها...</option></select><p id='msg'></p><button onclick='nextQ()'>🎯 سؤال بعدی بر اساس نقطه ضعفم</button><div id='nq'></div><div id='qs'></div><script>const esc=s=>String(s??'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[c]));(async()=>{let chs=await(await fetch('/chapters')).json();let sel=document.getElementById('ch');sel.innerHTML=chs.map(c=>`<option value='${c.id}'>فصل ${c.number}: ${esc(c.title)} (شناسه ${c.id})</option>`).join('');if(chs.length)load();else document.getElementById('msg').textContent='هنوز فصلی ثبت نشده؛ اول اکسل را از /import وارد کن.'})();async function load(){let id=document.getElementById('ch').value;if(!id)return;let qs=await(await fetch('/chapters/'+id+'/questions')).json();document.getElementById('qs').innerHTML=qs.length?qs.map(q=>`<div class=q><small>سؤال ${q.id} | ${q.type==='descriptive'?'تشریحی':'تستی'} | سختی ${q.difficulty}</small><p><b>${esc(q.prompt||q.title)}</b></p>`+(q.options?(q.options||[]).map(o=>`<div class=opt>• ${esc(o)}</div>`).join(''):'<div>پاسخ تشریحی دانش‌آموز از همین‌جا گرفته می‌شود.</div>')+(q.explanation?`<p><small>توضیح: ${esc(q.explanation)}</small></p>`:'')+`</div>`).join(''):'<p>در این فصل سؤالی نیست.</p>'}</script></body></html>"""


@app.get("/me/mastery")
def my_mastery(user_id: int, db: Session = Depends(get_db)) -> list[dict]:
    rows = db.query(Mastery).filter(Mastery.user_id == user_id).all()
    out=[]
    for m in rows:
        c=db.query(Concept).filter(Concept.id==m.concept_id).first()
        out.append({"concept_id": m.concept_id, "concept": c.title if c else None, "score": m.score})
    return out


# -------------------------
# ثبت پاسخ دانش‌آموز و تصحیح تستی
# -------------------------

class AttemptCreate(BaseModel):
    user_id: int
    question_id: int
    answer: str  # شماره گزینه از صفر: "0" تا "3"


@app.post("/attempts")
def create_attempt(payload: AttemptCreate, db: Session = Depends(get_db)) -> dict:
    user = db.query(User).filter(User.id == payload.user_id).first()
    if not user:
        raise HTTPException(404, "کاربر پیدا نشد")
    q = db.query(Question).filter(Question.id == payload.question_id).first()
    if not q:
        raise HTTPException(404, "سؤال پیدا نشد")
    is_correct = str(payload.answer) == str(q.answer_key)
    score = 100 if is_correct else 0
    feedback = "آفرین، پاسخ درست است." if is_correct else "پاسخ درست نیست. دوباره به متن درس این مبحث نگاه کن."
    db.add(Attempt(user_id=user.id, question_id=q.id, answer_text=str(payload.answer),
                   is_correct=is_correct, score=score, feedback=feedback))
    if q.concept_id:
        m = db.query(Mastery).filter(Mastery.user_id == user.id, Mastery.concept_id == q.concept_id).first()
        weight = 10 * (q.difficulty or 1)
        if not m:
            m = Mastery(user_id=user.id, concept_id=q.concept_id, score=50)
            db.add(m); db.flush()
        m.score = max(0, min(100, m.score + (weight if is_correct else -weight)))
    db.commit()
    return {"is_correct": is_correct, "score": score, "feedback": feedback, "question_id": q.id}


@app.get("/demo/attempt")
def demo_attempt(db: Session = Depends(get_db)) -> dict:
    # فقط برای تست اولیه: کاربر آزمایشی ۱ را می‌سازد و به سؤال ۱ جواب درست می‌دهد
    user = db.query(User).filter(User.phone == "09000000000").first()
    if not user:
        user = User(phone="09000000000", full_name="دانش‌آموز آزمایشی")
        db.add(user); db.flush()
    q = db.query(Question).filter(Question.id == 1).first()
    if not q:
        raise HTTPException(404, "سؤال ۱ پیدا نشد")
    result = create_attempt(AttemptCreate(user_id=user.id, question_id=q.id, answer=q.answer_key), db)
    mastery = db.query(Mastery).filter(Mastery.user_id == user.id, Mastery.concept_id == q.concept_id).first()
    return {"user_id": user.id, "correct_answer_sent": q.answer_key, **result,
            "mastery_after": mastery.score if mastery else None}


@app.get("/app", response_class=HTMLResponse)
def frontend():
    return """<!doctype html><html lang='fa' dir='rtl'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><style>body{font-family:Tahoma;max-width:640px;margin:16px auto;padding:0 14px}input,textarea,button{width:100%;padding:12px;margin:6px 0;font-size:16px}button{background:#157347;color:#fff;border:0;border-radius:8px}.q{border:1px solid #ddd;border-radius:10px;padding:14px;margin:12px 0}.opt{display:block;margin:7px 0}</style></head><body><h2>ورود دانش‌آموز — علوم ششم فصل ۱</h2><input id='phone' placeholder='شماره موبایل'><button onclick='req()'>دریافت کد</button><input id='code' placeholder='کد تایید'><button onclick='verify()'>ورود و دیدن سؤال‌ها</button><p id='msg'></p><div id='qs'></div><script>let userId=0;const m=t=>document.getElementById('msg').textContent=t;async function req(){let r=await fetch('/auth/request-otp',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({phone:document.getElementById('phone').value})});let d=await r.json();if(d.test_code){document.getElementById('code').value=d.test_code;m('کد تست خودکار وارد شد: '+d.test_code)}else m(JSON.stringify(d))}async function verify(){let r=await fetch('/auth/verify-otp',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({phone:document.getElementById('phone').value,code:document.getElementById('code').value})});let d=await r.json();if(!d.user_id)return m(JSON.stringify(d));userId=d.user_id;m('وارد شدی');load()}async function load(){let qs=await(await fetch('/chapters/2/questions')).json();document.getElementById('qs').innerHTML=qs.map(q=>{let body=q.type==='descriptive'?`<textarea id='a${q.id}' rows='3' placeholder='پاسخت را بنویس...'></textarea>`:(q.options||[]).map((o,i)=>`<label class=opt><input type=radio name=q${q.id} value=${i}> ${o}</label>`).join('');return `<div class=q><b>${q.prompt||q.title}</b><br><small>${q.type==='descriptive'?'تشریحی':'تستی'}</small>${body}<button onclick="ans(${q.id},'${q.type}')">ثبت پاسخ</button><p id='r${q.id}'></p></div>`}).join('')}async function nextQ(){let d=await(await fetch('/next-question?user_id='+userId+'&chapter_id=2')).json();if(!d.question)return alert(JSON.stringify(d));let q=d.question;let body=q.type==='descriptive'?`<textarea id='a${q.id}' rows='3' placeholder='پاسخت را بنویس...'></textarea>`:(q.options||[]).map((o,i)=>`<label class=opt><input type=radio name=q${q.id} value=${i}> ${o}</label>`).join('');document.getElementById('nq').innerHTML=`<div class=q><b>مبحث ضعیف: ${d.concept} (تسلط ${d.mastery_score})</b><br>${q.prompt}<br><small>${q.type==='descriptive'?'تشریحی':'تستی'}</small>${body}<button onclick="ans(${q.id},'${q.type}');setTimeout(nextQ,600)">ثبت و سؤال بعدی</button><p id='r${q.id}'></p></div>`}async function ans(id,type){let url,ansText;if(type==='descriptive'){ansText=document.getElementById('a'+id).value;url='/ai/grade-descriptive'}else{let a=document.querySelector(`input[name=q${id}]:checked`);if(!a)return alert('گزینه انتخاب کن');ansText=a.value;url='/attempts'}let r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_id:userId,question_id:id,answer:ansText})});let d=await r.json();document.getElementById('r'+id).innerText=(d.feedback?('نتیجه: '+d.feedback+(d.score!==null&&d.score!==undefined?' | نمره: '+d.score:'')):'')+(d.correct_answer?('\\n\\n✅ پاسخ صحیح (بانک سؤال): '+d.correct_answer):'')+(d.explanation?('\\n\\nتوضیح: '+d.explanation):'')||JSON.stringify(d)}</script></body></html>"""

@app.post("/import-excel")
async def import_excel(file: UploadFile = File(...), db: Session = Depends(get_db), x_admin_key: str | None = Header(default=None)) -> dict:
    expected_admin = os.getenv("ADMIN_KEY", "")
    if not expected_admin or not x_admin_key or not hmac.compare_digest(x_admin_key, expected_admin):
        raise HTTPException(403, "رمز ادمین اشتباه است یا ADMIN_KEY در لیارا ست نشده")
    import openpyxl
    data=await file.read()
    wb=openpyxl.load_workbook(_io.BytesIO(data), data_only=True)
    ws=wb.active
    headers=[str(c.value).strip() if c.value is not None else "" for c in ws[1]]
    created=0; skipped=[]
    for idx,row_cells in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        row={headers[i]: (str(v).strip() if v is not None else "") for i,v in enumerate(row_cells) if i < len(headers)}
        if not row.get("prompt"): continue
        try:
            chapter=_find_or_create_chapter(db,row)
            ct=row.get("concept_title") or "بدون مبحث"
            concept=db.query(Concept).filter(Concept.chapter_id==chapter.id,Concept.title==ct).first()
            if not concept: concept=Concept(chapter_id=chapter.id,title=ct,description=row.get("concept_description") or ""); db.add(concept); db.flush()
            # گزینه‌ها: option1..4 یا ستون options با جداکننده |
            opts=[row.get(f"option{i}","") for i in range(1,5)]
            if row.get("options"): opts=[x.strip() for x in row["options"].split("|")]
            opts=[o for o in opts if o]
            typ=(row.get("type") or ("choice" if opts else "descriptive")).strip()
            ans=row.get("correct_answer") or ""
            if typ=="choice" and ans in opts: ans=str(opts.index(ans))
            q=Question(concept_id=concept.id,question_type=typ,prompt=row["prompt"],choices_json=json.dumps(opts,ensure_ascii=False) if opts else None,answer_key=ans,explanation=row.get("explanation") or None,difficulty=int(row.get("difficulty") or 2),is_active=True)
            db.add(q); db.flush(); created+=1
        except Exception as e:
            skipped.append({"row":idx,"error":str(e)})
            db.rollback()
    db.commit()
    return {"ok":True,"created":created,"skipped":skipped}



# -------------------------
# پنل مدیریت بانک سؤال + درگاه AI تشریحی
# -------------------------
from fastapi import Header

def require_admin(x_admin_key: str | None = Header(default=None)):
    expected = os.getenv("ADMIN_KEY", "")
    if not expected or x_admin_key != expected:
        raise HTTPException(403, "دسترسی مدیریت ندارید")
    return True

class QuestionCreate(BaseModel):
    chapter_id: int
    concept_title: str
    concept_description: str | None = None
    type: str = "choice"
    prompt: str
    options: list[str] | None = None
    correct_answer: str | None = None
    explanation: str | None = None
    difficulty: int = 2

@app.post("/admin/questions")
def admin_create_question(payload: QuestionCreate, db: Session = Depends(get_db), _=Depends(require_admin)) -> dict:
    chapter = db.query(Chapter).filter(Chapter.id == payload.chapter_id).first()
    if not chapter:
        raise HTTPException(404, "فصل پیدا نشد")
    if payload.type == "choice":
        if not payload.options or payload.correct_answer is None:
            raise HTTPException(400, "برای سؤال تستی گزینه‌ها و پاسخ صحیح لازم است")
    if payload.type == "descriptive" and not payload.correct_answer:
        raise HTTPException(400, "برای سؤال تشریحی پاسخ مرجع بانک لازم است")
    concept = db.query(Concept).filter(Concept.chapter_id == chapter.id, Concept.title == payload.concept_title).first()
    if not concept:
        concept = Concept(chapter_id=chapter.id, title=payload.concept_title, description=payload.concept_description or "")
        db.add(concept); db.flush()
    q = Question(concept_id=concept.id, question_type=payload.type, prompt=payload.prompt,
                 choices_json=json.dumps(payload.options, ensure_ascii=False) if payload.options else None,
                 answer_key=payload.correct_answer, explanation=payload.explanation,
                 difficulty=payload.difficulty, is_active=True)
    db.add(q); db.commit(); db.refresh(q)
    return {"ok": True, "question_id": q.id, "concept_id": concept.id}

@app.get("/admin/questions")
def admin_list_questions(chapter_id: int, db: Session = Depends(get_db), _=Depends(require_admin)) -> list[dict]:
    rows = db.query(Question).join(Concept).filter(Concept.chapter_id == chapter_id).order_by(Question.id).all()
    return [{"id": q.id, "type": q.question_type, "prompt": q.prompt,
             "options": json.loads(q.choices_json) if q.choices_json else None,
             "correct_answer": q.answer_key, "concept_id": q.concept_id,
             "difficulty": q.difficulty, "is_active": q.is_active} for q in rows]

class DescriptiveAttempt(BaseModel):
    user_id: int
    question_id: int
    answer: str

@app.post("/ai/grade-descriptive")
def grade_descriptive(payload: DescriptiveAttempt, db: Session = Depends(get_db)) -> dict:
    q = db.query(Question).filter(Question.id == payload.question_id, Question.question_type == "descriptive").first()
    if not q:
        raise HTTPException(404, "سؤال تشریحی پیدا نشد")
    if not q.answer_key:
        raise HTTPException(400, "برای این سؤال پاسخ مرجع در بانک ثبت نشده است")
    passage = ""
    if q.concept_id:
        row = db.query(SourcePassage).filter(SourcePassage.concept_id == q.concept_id).order_by(SourcePassage.id.desc()).first()
        if row:
            passage = row.content
    api_key = os.getenv("AI_API_KEY", "")
    base_url = os.getenv("AI_BASE_URL", "https://api.gapgpt.ir/v1").rstrip("/")
    model = os.getenv("AI_MODEL", "gapgpt-gemma-26b-a4b")
    if not api_key:
        db.add(Attempt(user_id=payload.user_id, question_id=q.id, answer_text=payload.answer,
                       is_correct=None, score=None, feedback="در انتظار بررسی معلم"))
        db.commit()
        return {"status": "pending_review", "feedback": "در انتظار بررسی معلم", "score": None, "correct_answer": q.answer_key, "explanation": q.explanation}
    import urllib.request
    prompt_text = (
        "تو معلم ایرانی هستی. فقط بر اساس «متن درس» و «پاسخ مرجع» زیر پاسخ دانش‌آموز را تصحیح کن و ایرادهای مشخص پاسخ او را بگو (کدام بخش اشتباه/ناقص/اضافی است و چرا). "
        "اگر پاسخ در متن درس و پاسخ مرجع نیست، بگو در درس نیست؛ از دانش عمومی خودت استفاده نکن. "
        'فقط و فقط یک JSON معتبر برگردان، بدون هیچ متن یا علامت دیگری قبل یا بعدش، دقیقاً با این شکل: {"score": عدد 0 تا 100, "feedback": "در دو تا چهار جمله فارسی: چه بخشی درست است، ایرادهای مشخص پاسخ دانش‌آموز چیست و چه چیزی را باید اصلاح کند"}\n\n'
        f"متن درس:\n{passage}\n\nپاسخ مرجع:\n{q.answer_key}\n\nسؤال:\n{q.prompt}\n\nپاسخ دانش‌آموز:\n{payload.answer}"
    )
    body = json.dumps({"model": model, "temperature": 0,
                       "messages": [{"role": "user", "content": prompt_text}]}).encode()
    req = urllib.request.Request(base_url + "/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode())
    except Exception as e:
        raise HTTPException(502, f"خطا در تماس با AI: {e}")
    content = data["choices"][0]["message"]["content"] or ""
    parsed = None
    try:
        parsed = json.loads(content)
    except Exception:
        import re as _re
        m2 = _re.search(r"\{.*\}", content, flags=_re.S)
        if m2:
            try: parsed = json.loads(m2.group(0))
            except Exception: parsed = None
    if isinstance(parsed, dict) and "score" in parsed:
        score = int(max(0, min(100, parsed.get("score", 0))))
        feedback = str(parsed.get("feedback", "")).strip()[:2000] or content.strip()[:2000]
    else:
        # مدل JSON نداد: متن خامش را همان بازخورد دانش‌آموز نشان بده، و نمره را از متن دربیاور
        import re as _re
        m3 = _re.search(r"(\d{1,3})\s*(?:/ ?100|از\s*100|امتیاز|نمره)", content)
        score = int(m3.group(1)) if m3 else 50
        score = max(0, min(100, score))
        feedback = content.strip()[:2000] or "پاسخ شما بررسی شد."
    is_correct = score >= 60
    db.add(Attempt(user_id=payload.user_id, question_id=q.id, answer_text=payload.answer,
                   is_correct=is_correct, score=score, feedback=feedback))
    db.add(AIUsage(user_id=payload.user_id, operation="grade_descriptive", model_name=model,
                   input_tokens=int(data.get("usage", {}).get("prompt_tokens", 0) or 0),
                   output_tokens=int(data.get("usage", {}).get("completion_tokens", 0) or 0)))
    if q.concept_id:
        m = db.query(Mastery).filter(Mastery.user_id == payload.user_id, Mastery.concept_id == q.concept_id).first()
        if not m:
            m = Mastery(user_id=payload.user_id, concept_id=q.concept_id, score=50); db.add(m); db.flush()
        delta = int((score - 50) / 5)
        m.score = max(0, min(100, m.score + delta))
    db.commit()
    return {"status": "graded", "score": score, "is_correct": is_correct, "feedback": feedback, "model": model, "correct_answer": q.answer_key, "explanation": q.explanation}


# -------------------------
# ورود سؤال از اکسل (فعلاً بدون رمز)
# -------------------------
import io as _io

def _find_or_create_chapter(db, row):
    gn=int(row.get("grade_number") or 6); chn=int(row.get("chapter_number") or 1)
    grade=db.query(Grade).filter(Grade.number==gn).first()
    subject=db.query(Subject).filter(Subject.grade_id==grade.id,Subject.title==(row.get("subject_title") or "علوم تجربی")).first()
    if not subject: subject=Subject(grade_id=grade.id,title=row.get("subject_title") or "علوم تجربی"); db.add(subject); db.flush()
    book=db.query(Book).filter(Book.subject_id==subject.id,Book.title==(row.get("book_title") or "علوم تجربی ششم")).first()
    if not book: book=Book(subject_id=subject.id,title=row.get("book_title") or "علوم تجربی ششم"); db.add(book); db.flush()
    chapter=db.query(Chapter).filter(Chapter.book_id==book.id,Chapter.number==chn).first()
    if not chapter: chapter=Chapter(book_id=book.id,number=chn,title=(row.get("chapter_title") or f"فصل {chn}")); db.add(chapter); db.flush()
    return chapter

@app.get("/import", response_class=HTMLResponse)
def import_page():
    return """<!doctype html><html lang='fa' dir='rtl'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>ورود اکسل سؤال‌ها</title><style>body{font-family:Tahoma,sans-serif;max-width:640px;margin:20px auto;padding:0 14px}input,button{width:100%;padding:12px;margin:8px 0;font-size:16px}button{background:#157347;color:#fff;border:0;border-radius:8px}code{background:#eee;padding:2px 5px}</style></head><body><h2>افزودن سؤال از فایل اکسل (با رمز ادمین)</h2><p>ستون‌ها: <code>grade_number, subject_title, book_title, chapter_number, chapter_title, concept_title, concept_description, type, prompt, option1..option4, correct_answer, explanation, difficulty</code></p><p>نوع: <code>choice</code> تستی، <code>descriptive</code> تشریحی.</p><input type='password' id='k' placeholder='رمز ادمین (ADMIN_KEY)'><input type='file' id='f' accept='.xlsx,.xls'><button onclick='go()'>آپلود و ثبت در بانک سؤال</button><pre id='m'></pre><script>async function go(){let f=document.getElementById('f').files[0];if(!f)return alert('فایل انتخاب کن');let fd=new FormData();fd.append('file',f);let r=await fetch('/import-excel',{method:'POST',headers:{'X-Admin-Key':document.getElementById('k').value},body:fd});document.getElementById('m').textContent=await r.text()}</script></body></html>"""



# -------------------------
# حلقه یادگیری: سؤال بعدی بر اساس ضعیف‌ترین مفهوم
# -------------------------

def _mastery_map(db, user_id):
    return {m.concept_id: m.score for m in db.query(Mastery).filter(Mastery.user_id == user_id).all()}

def _attempt_counts(db, user_id):
    counts = {}
    for qid, n in db.query(Attempt.question_id, func.count(Attempt.id)).filter(Attempt.user_id == user_id).group_by(Attempt.question_id).all():
        counts[qid] = n
    return counts

@app.get("/next-question")
def next_question(user_id: int, chapter_id: int, db: Session = Depends(get_db)) -> dict:
    chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if not chapter:
        raise HTTPException(404, "فصل پیدا نشد")
    concepts = db.query(Concept).filter(Concept.chapter_id == chapter_id).all()
    if not concepts:
        raise HTTPException(404, "در این فصل مبحثی ثبت نشده است")
    mastery = _mastery_map(db, user_id)
    counts = _attempt_counts(db, user_id)
    # ضعیف‌ترین مفهوم اول: ندیده‌ها 50 حساب می‌شوند؛ کمترین نمره برنده است
    concepts_sorted = sorted(concepts, key=lambda c: mastery.get(c.id, 50))
    for concept in concepts_sorted:
        qs = (db.query(Question).filter(Question.concept_id == concept.id, Question.is_active == True)
              .order_by(Question.difficulty.asc(), Question.id.asc()).all())
        if not qs:
            continue
        # سؤالی که کمتر از همه جواب داده شده اول می‌آید؛ سؤال تکراری پشت سر می‌ماند
        qs.sort(key=lambda q: counts.get(q.id, 0))
        q = qs[0]
        return {"concept_id": concept.id, "concept": concept.title,
                "mastery_score": mastery.get(concept.id, 50),
                "seen_before": counts.get(q.id, 0) > 0,
                "question": {"id": q.id, "type": q.question_type, "prompt": q.prompt,
                             "options": json.loads(q.choices_json) if q.choices_json else None,
                             "difficulty": q.difficulty}}
    raise HTTPException(404, "در این فصل سؤال فعالی نیست")

@app.get("/me/progress")
def my_progress(user_id: int, chapter_id: int, db: Session = Depends(get_db)) -> dict:
    concepts = db.query(Concept).filter(Concept.chapter_id == chapter_id).all()
    mastery = _mastery_map(db, user_id)
    counts = _attempt_counts(db, user_id)
    out = []
    for c in concepts:
        qs = db.query(Question).filter(Question.concept_id == c.id, Question.is_active == True).all()
        attempted = sum(1 for q in qs if counts.get(q.id, 0) > 0)
        out.append({"concept_id": c.id, "concept": c.title,
                    "mastery_score": mastery.get(c.id, 50), "seen": c.id in mastery,
                    "questions": len(qs), "attempted_questions": attempted})
    total_q = sum(x["questions"] for x in out)
    done_q = sum(x["attempted_questions"] for x in out)
    pct = round(100 * done_q / total_q) if total_q else 0
    weak = min(out, key=lambda x: x["mastery_score"]) if out else None
    return {"chapter_id": chapter_id, "progress_pct": pct, "attempted": done_q, "total_questions": total_q,
            "weakest_concept": weak, "concepts": out}


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
