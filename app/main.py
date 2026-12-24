from fastapi import FastAPI

app = FastAPI(title="Twiggy Genie")


@app.get("/health")
def health():
    # Must never touch the database, so uptime pings do not use up Neon hours.
    return {"status": "ok"}
