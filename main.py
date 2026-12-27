import os
from fastapi import FastAPI
import psycopg2

app = FastAPI(title="My Backend")


@app.get("/")
def home():
    return {"message": "Backend is running on Liara"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/db-test")
def db_test():
    try:
        database_url = os.getenv("DATABASE_URL")

        if not database_url:
            return {
                "database": "error",
                "detail": "DATABASE_URL is not set in Liara environment variables"
            }

        # بعضی سرویس‌ها آدرس را با postgres:// می‌دهند، psycopg2 با آن مشکل دارد
        if database_url.startswith("postgres://"):
            database_url = database_url.replace("postgres://", "postgresql://", 1)

        conn = psycopg2.connect(database_url)
        cur = conn.cursor()

        cur.execute("SELECT version();")
        version = cur.fetchone()[0]

        cur.execute("SELECT 1;")
        result = cur.fetchone()[0]

        cur.close()
        conn.close()

        return {
            "database": "ok",
            "result": result,
            "postgres_version": version
        }

    except Exception as e:
        return {
            "database": "error",
            "detail": str(e)
        }


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
