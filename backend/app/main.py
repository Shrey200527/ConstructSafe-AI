from fastapi import FastAPI

app = FastAPI(
    title="ConstructSafe AI",
    description="Construction Site Safety Intelligence API",
    version="0.1.0"
)

@app.get("/")
def root():
    return {
        "project": "ConstructSafe AI",
        "description": "Construction Site Safety Intelligence API",
        "version": "0.1.0",
        "status": "running",
        "documentation": "/docs"
    }

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "project": "ConstructSafe AI"
    }