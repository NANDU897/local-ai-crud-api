# Local AI CRUD API (FastAPI + Ollama + systemd)

## 1. Install Ollama and a model
```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull llama3.2
```

## 2. Set up the project
Put these files in `~/ai-crud`, then:
```bash
cd ~/ai-crud
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn main:app --reload
```
Open http://127.0.0.1:8000/docs to try every endpoint. Press Ctrl+C to stop before step 3.

## 3. Run it as a service
```bash
sed "s/YOUR_USER/$USER/g" ai-crud.service | sudo tee /etc/systemd/system/ai-crud.service
sudo systemctl daemon-reload
sudo systemctl enable --now ai-crud
systemctl status ai-crud
journalctl -u ai-crud -f
```
This assumes a normal user whose project is in `/home/<user>/ai-crud`.

## 4. Try it
```bash
curl -X POST localhost:8000/records -H 'Content-Type: application/json' \
  -d '{"title":"First note","content":"Hello"}'
curl localhost:8000/records
curl localhost:8000/records/1
curl -X PUT localhost:8000/records/1 -H 'Content-Type: application/json' \
  -d '{"title":"Edited","content":"Updated text"}'
curl -X POST localhost:8000/ai/ask -H 'Content-Type: application/json' \
  -d '{"question":"What is systemd?"}'
curl -X DELETE localhost:8000/records/1
```

## 5. Prove auto-restart works
```bash
sudo systemctl kill -s SIGKILL ai-crud
sleep 5
systemctl status ai-crud      # running again, with a new PID
```

## How it fits together
- `POST /ai/ask` calls Ollama on port 11434 and saves the question as `title` and the answer as `content`, so Q&A history uses the same CRUD endpoints as notes.
- There is no authentication, so the service listens only on `127.0.0.1`.
