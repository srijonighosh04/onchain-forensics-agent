# On-Chain Forensics Agent

An autonomous agent that traces blockchain wallet activity to detect money-laundering patterns.

## Project Structure

- `/backend` — FastAPI application (Python)
- `/frontend` — Next.js (App Router) + TypeScript + Tailwind CSS application (Node.js)
- `/shared` — Shared type definitions between frontend and backend

---

## Setup & Run Instructions

### Prerequisites
- Python 3.10+
- Node.js 18+ (npm 9+)
- Docker (optional, for local database)

---

### Backend Setup

1. **Navigate to the backend directory**:
   ```bash
   cd backend
   ```

2. **Create a virtual environment**:
   ```bash
   python -m venv .venv
   ```

3. **Activate the virtual environment**:
   - **Windows (PowerShell)**:
     ```powershell
     .venv\Scripts\Activate.ps1
     ```
   - **macOS/Linux**:
     ```bash
     source .venv/bin/activate
     ```

4. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

5. **Set up local environment variables**:
   Create a `.env` file based on `.env.example`:
   ```bash
   cp .env.example .env
   ```
   Fill in the placeholders (`ETHERSCAN_API_KEY`, `ANTHROPIC_API_KEY`, etc.) as needed.

6. **Run the backend**:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
   The backend will be running at `http://localhost:8000`. You can check the health endpoint at `http://localhost:8000/health`.

---

### Frontend Setup

1. **Navigate to the frontend directory**:
   ```bash
   cd frontend
   ```

2. **Install dependencies**:
   ```bash
   npm install
   ```

3. **Set up local environment variables**:
   Create a `.env.local` file based on `.env.example`:
   ```bash
   cp .env.example .env.local
   ```

4. **Run the development server**:
   ```bash
   npm run dev
   ```
   The frontend will be running at `http://localhost:3000`.

---

### Running the Database (Docker)

To spin up a local PostgreSQL instance:
```bash
docker compose up -d
```
The database will run on `localhost:5432` with username `postgres`, password `password123`, and database `onchain_forensics`.
