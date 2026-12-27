from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def home():
    return {"message": "بک‌اند روی لیارا روشن است"}

@app.get("/health")
def health():
    return {"status": "ok"}
