import os
import json
from datetime import datetime
from groq import Groq
from sqlalchemy.orm import Session
from models import Task

# Client Groq pour le chat (séparé du client utilisé pour la transcription dans main.py,
# mais utilise la même clé d'API GROQ_API_KEY)
groq_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

# Modèle Groq avec support des tool calls.
# Alternatives possibles : "llama-3.1-8b-instant" (plus rapide, moins précis)
MODEL = "llama-3.3-70b-versatile"

# Définition des outils (format OpenAI/Groq)
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "create_task",
            "description": "Crée une nouvelle tâche dans la base de données",
            "parameters": {
                "type": "object",
                "properties": {
                    "title":       {"type": "string", "description": "Titre de la tâche"},
                    "description": {"type": "string", "description": "Description détaillée"},
                    "assigned_to": {"type": "string", "description": "Personne assignée"},
                    "due_date":    {"type": "string", "description": "Date limite (format JJ/MM/AAAA)"},
                    "status":      {"type": "string", "description": "Statut : 'à faire', 'en cours', 'terminé'"},
                },
                "required": ["title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_tasks",
            "description": "Liste toutes les tâches, avec un filtre optionnel",
            "parameters": {
                "type": "object",
                "properties": {
                    "assigned_to": {"type": "string", "description": "Filtrer par personne"},
                    "status":      {"type": "string", "description": "Filtrer par statut"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_task",
            "description": "Modifie une tâche existante par son id",
            "parameters": {
                "type": "object",
                "properties": {
                    "id":          {"type": "integer", "description": "ID de la tâche"},
                    "title":       {"type": "string",  "description": "Nouveau titre"},
                    "description": {"type": "string",  "description": "Nouvelle description"},
                    "assigned_to": {"type": "string",  "description": "Nouvelle personne assignée"},
                    "due_date":    {"type": "string",  "description": "Nouvelle date limite"},
                    "status":      {"type": "string",  "description": "Nouveau statut"},
                },
                "required": ["id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_task",
            "description": "Supprime une tâche par son id",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "description": "ID de la tâche à supprimer"},
                },
                "required": ["id"],
            },
        },
    },
]


def get_system_prompt():
    today = datetime.now().strftime("%d/%m/%Y")
    return f"""Tu es un assistant de gestion de tâches.
Tu aides l'utilisateur à créer, modifier, assigner, et supprimer des tâches.
Aujourd'hui nous sommes le {today}. Utilise toujours cette année par défaut quand l'utilisateur ne précise pas l'année d'une date.
Quand l'utilisateur te demande d'agir sur les tâches, utilise les outils disponibles.
Réponds toujours en français, de manière concise et claire.
Après chaque action, confirme ce que tu as fait."""


def execute_tool(tool_name: str, tool_input: dict, db: Session) -> str:
    if tool_name == "create_task":
        task = Task(
            title=tool_input.get("title"),
            description=tool_input.get("description", ""),
            assigned_to=tool_input.get("assigned_to", ""),
            due_date=tool_input.get("due_date", ""),
            status=tool_input.get("status", "à faire"),
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        return f"Tâche créée avec l'ID {task.id} : {task.title}"

    elif tool_name == "list_tasks":
        query = db.query(Task)
        if tool_input.get("assigned_to"):
            query = query.filter(Task.assigned_to.ilike(f"%{tool_input['assigned_to']}%"))
        if tool_input.get("status"):
            query = query.filter(Task.status == tool_input["status"])
        tasks = query.all()
        if not tasks:
            return "Aucune tâche trouvée."
        return "\n".join(
            f"[ID {t.id}] {t.title} | Assigné à : {t.assigned_to or 'personne'} "
            f"| Statut : {t.status} | Échéance : {t.due_date or 'non définie'}"
            for t in tasks
        )

    elif tool_name == "update_task":
        task = db.query(Task).filter(Task.id == tool_input["id"]).first()
        if not task:
            return f"Tâche ID {tool_input['id']} introuvable."
        if "title"       in tool_input: task.title       = tool_input["title"]
        if "description" in tool_input: task.description = tool_input["description"]
        if "assigned_to" in tool_input: task.assigned_to = tool_input["assigned_to"]
        if "due_date"    in tool_input: task.due_date    = tool_input["due_date"]
        if "status"      in tool_input: task.status      = tool_input["status"]
        db.commit()
        return f"Tâche ID {task.id} mise à jour."

    elif tool_name == "delete_task":
        task = db.query(Task).filter(Task.id == tool_input["id"]).first()
        if not task:
            return f"Tâche ID {tool_input['id']} introuvable."
        title = task.title
        db.delete(task)
        db.commit()
        return f"Tâche '{title}' (ID {tool_input['id']}) supprimée."

    return "Outil inconnu."


def chat(messages: list, db: Session) -> str:
    full_messages = [{"role": "system", "content": get_system_prompt()}] + messages

    while True:
        response = groq_client.chat.completions.create(
            model=MODEL,
            messages=full_messages,
            tools=TOOLS,
            tool_choice="auto",
        )

        message = response.choices[0].message

        if message.tool_calls:
            # On réinjecte le message assistant (avec ses tool_calls) dans l'historique
            full_messages.append({
                "role": "assistant",
                "content": message.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in message.tool_calls
                ],
            })

            for tool_call in message.tool_calls:
                tool_name = tool_call.function.name
                tool_input = json.loads(tool_call.function.arguments)

                result = execute_tool(tool_name, tool_input, db)

                # Groq (comme OpenAI) exige un tool_call_id pour relier
                # la réponse de l'outil à l'appel correspondant
                full_messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result,
                })

        else:
            return message.content or ""