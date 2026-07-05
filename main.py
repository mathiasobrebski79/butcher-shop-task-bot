from fastapi import FastAPI, Depends, UploadFile, File
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from models import Task, init_db, get_db
from bot import chat
from groq import Groq
import os

app = FastAPI(title="Gestionnaire de tâches")

init_db()

# Client Groq uniquement pour la transcription Whisper (quota séparé du chat)
groq_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def root():
    return FileResponse("static/index.html")


# --- Routes API tâches ---

@app.get("/tasks")
def get_tasks(db: Session = Depends(get_db)):
    tasks = db.query(Task).all()
    return [
        {
            "id":          t.id,
            "title":       t.title,
            "description": t.description,
            "assigned_to": t.assigned_to,
            "status":      t.status,
            "due_date":    t.due_date,
            "created_at":  t.created_at,
        }
        for t in tasks
    ]


# --- Route transcription audio (Whisper via Groq, quota séparé) ---

ARTEFACTS = [
    "sous-titrage société radio-canada",
    "société radio-canada",
]

@app.post("/transcribe")
async def transcribe(file: UploadFile = File(...)):
    audio_bytes = await file.read()
    transcription = groq_client.audio.transcriptions.create(
        file=(file.filename, audio_bytes, file.content_type),
        model="whisper-large-v3-turbo",
        language="fr",
        response_format="text",
    )

    texte = transcription.strip()
    if any(a in texte.lower() for a in ARTEFACTS) or len(texte) == 0:
        return {"text": ""}

    return {"text": texte}


# --- Route chatbot ---

class ChatRequest(BaseModel):
    messages: list


@app.post("/chat")
def chat_endpoint(request: ChatRequest, db: Session = Depends(get_db)):
    reply = chat(request.messages, db)
    return {"reply": reply}
