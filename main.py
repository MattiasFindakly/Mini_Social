from fastapi import FastAPI
app = FastAPI()

@app.get("/")
def hej():
    return {"hej": "världen"}