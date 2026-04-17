# AI-Assisted Customer Support Response Generator

This project implements a policy-grounded customer support assistant with:

- Flask backend
- BM25 retrieval (`rank_bm25`) over local policy documents
- OpenAI API response generation
- React + Vite frontend

## Folder Structure

```text
Project_Assistant/
├─ Backend/
│  ├─ app.py
│  ├─ policies.json
│  └─ requirements.txt
├─ Frontend/
│  ├─ index.html
│  ├─ package.json
│  ├─ vite.config.js
│  └─ src/
│     ├─ App.jsx
│     ├─ main.jsx
│     └─ index.css
└─ README.md
```

## Backend Setup

```bash
cd Backend
python -m venv .venv
# Windows
.venv\Scripts\activate

pip install -r requirements.txt
```

Create `Backend/.env`:

```env
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=gpt-4o-mini
OPENAI_MODEL_FALLBACKS=
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MAX_RETRIES=3
OPENAI_RETRY_BASE_SECONDS=1.0
BM25_THRESHOLD=1.0
```

Run backend:

```bash
python app.py
```

Backend default URL: `http://localhost:5000`

## Frontend Setup (React + Vite)

```bash
cd Frontend
npm install
npm run dev
```

Frontend default URL: `http://localhost:5173`

`vite.config.js` already proxies `/api` and `/health` to backend.

Optional env override in `Frontend/.env`:

```env
VITE_API_BASE_URL=http://localhost:5000
```

## API Endpoints

- `GET /health`
- `GET /api/policies`
- `POST /api/generate`

Example request:

```json
{
  "query": "My product arrived damaged. Can I get a refund?",
  "mode": "strict"
}
```

## Prompt Modes

- `strict`: temperature `0.2`, max tokens `150`
- `friendly`: temperature `0.7`, max tokens `200`
- `fallback` (automatic if BM25 score is low): temperature `0.1`, max tokens `80`

## Logging

Requests are logged in `Backend/support_ai.log` with:

- query
- selected mode
- BM25 score
- retrieved document titles
- prompt
- model response
