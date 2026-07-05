Depuis ollama.com, installe Ollama, puis :
ollama pull llama3.2
Lancer Ollama (dans un terminal séparé, il doit tourner en arrière-plan)
ollama serve


$env:GROQ_API_KEY="gsk_..."

uv run uvicorn main:app --reload --host 0.0.0.0 --port 8000
Ouvre ensuite http://localhost:8000 dans ton navigateur — tu verras le chatbot à gauche et le tableau des tâches à droite.
Ce que tu peux dire au bot :

"Crée une tâche 'Faire le rapport' pour Alice avec une échéance le 15/07/2025"
"Montre les tâches en cours"
"Passe la tâche 2 en statut terminé"
"Supprime la tâche 3"
"Quelles sont les tâches de Bob ?"

Le tableau se rafraîchit automatiquement après chaque action du bot. Les tâches sont conservées dans un fichier tasks.db SQLite qui se crée automatiquement au premier lancement.

https://console.groq.com/home