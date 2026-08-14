# On-Chain Forensics Agent

An autonomous forensic intelligence agent designed to trace blockchain wallet activities, identify sophisticated money-laundering (AML) patterns, and compile executive compliance reports.

---

## 1. Project Overview & Problem Statement

Centralized exchanges (CEXs) and decentralized protocols face intense regulatory pressure to prevent money laundering, sanctions evasion, and terrorist financing. Traditional compliance tools are often static, proprietary database lookups that fail to capture:
1. **Dynamic Chain Hopping**: Suspicious transaction patterns that split, hop, and merge across dozens of intermediate wallets.
2. **Obfuscation Tactics**: Structured transfers ("smurfing"), peel chains, and rapid automated bot movements.
3. **Actionable Explanations**: Raw graphs are hard for human compliance analysts to interpret.

The **On-Chain Forensics Agent** solves this by combining automated algorithmic pattern detectors with a ReAct-based AI compliance agent. The system crawls address transaction flows, builds directed multigraphs, alerts on specific laundering typologies, and generates plain-language regulatory narrative reports with an interactive chatbot follow-up.

---

## 2. System Architecture

Below is the conceptual architecture of the system:

```mermaid
graph TD
    %% Frontend Subsystem
    subgraph Frontend [Next.js Client app]
        UI[Interactive Dashboard / history]
        Cy[Cytoscape.js Graph Engine]
        Chat[Collapsible Chat Panel]
    end

    %% Backend Subsystem
    subgraph Backend [FastAPI Server Application]
        API[FastAPI Endpoints]
        GB[Graph Builder Service]
        Detect[Algorithmic Heuristic Detectors]
        Agent[ReAct Compliance Agent]
        DB[(SQLite / PostgreSQL)]
    end

    %% Third-party integrations
    subgraph External [External Services]
        Eth[Etherscan API / RPC Nodes]
        Claude[Anthropic Claude LLM]
    end

    %% Data flow directions
    UI -->|1. Submit Address| API
    API -->|2. Crawl Transfers| GB
    GB -->|3. Fetch Logs| Eth
    GB -->|4. Store Node Data| DB
    GB -->|5. Run Heuristics| Detect
    Detect -->|6. Run Deduplication| Detect
    API -->|7. Invoke ReAct Loop| Agent
    Agent -->|8. Request Tools| Claude
    Agent -->|9. Query Graph/Patterns| DB
    Agent -->|10. Output Report| API
    API -->|11. JSON Data| UI
    UI -->|12. Render Directed Multigraph| Cy
    Chat -->|13. Converse & Highlight Nodes| API
```

---

## 3. Detection Methodology

The system runs five automated algorithmic heuristic detectors to capture transaction profiles matching laundering phases:

| Heuristic Detector | AML Typology / Regulatory Context | Default Severity |
| :--- | :--- | :---: |
| **Mixer Contact** | Placement & Sanctions evasion (direct or hop-2 proximity to Tornado Cash, Railgun, OFAC lists). | `95` |
| **Peel Chain** | Suspicious layering (linear chains peeling off small amounts to centralized entry points). | `75` |
| **Structuring** | Smurfing (splitting large amounts into transaction clusters below regulatory limits). | `60` |
| **Fan-Out & Fan-In** | Dispersion and Consolidation (mule wallet distribution and integration cashout). | `50` |
| **High-Velocity Flow** | Algorithmic Laundering (rapid succession hops indicating script-driven laundering). | `40` |

*For a detailed mathematical and interview-prep friendly explanation of the detectors and risk scoring formula, read [METHODOLOGY.md](file:///c:/Users/SRIJONI%20GHOSH/OneDrive/Documents/Coding/onchain-forensics-agent/METHODOLOGY.md).*

---

## 4. ReAct Agent Design Pattern

Rather than utilizing a single-shot LLM prompt to summarize the graph, the system uses a **Reasoning and Acting (ReAct) agent** loop (`InvestigationChatAgent` / `InvestigationAgent`):

1. **Why Agentic?**
   - **Context Limits**: Tracing 200 nodes generates thousands of transaction records. Feeding this raw payload into a prompt causes context blowup, high cost, and hallucination.
   - **Dynamic Reasoning**: The agent starts by scanning the high-level metadata, then selectively uses database queries (e.g., `get_flagged_patterns`, `get_wallet_history`) to drill down on suspicious addresses.
2. **Tool-Use Integration**:
   - The agent is equipped with native tools to inspect graph structures, list timeline events, and query risk scores.
   - It outputs thoughts, chooses the next action, and parses results iteratively until compiling the final compliance report.

---

## 5. Technology Stack

| Component | Technology | Rationale |
| :--- | :--- | :--- |
| **Core Framework** | Next.js 15+ & React 19 | Server Component performance, clean client routing, and robust state tree. |
| **Styling** | Vanilla CSS + TailwindCSS | Dark mode theme matching compliance terminal aesthetics. |
| **Graph Rendering** | Cytoscape.js | High-performance canvas-based directed multigraph rendering for bezier transaction curves. |
| **Backend Framework** | FastAPI (Python 3.11) | Lightweight, asynchronous, auto-generated OpenAPI schemas. |
| **ORM & Database** | SQLAlchemy & Alembic (SQLite / Postgres) | Database flexibility enabling SQLite locally and Postgres in production. |
| **AI LLM Engine** | Anthropic Claude API | Superior reasoning capabilities for tool-use loops and compliance summaries. |
| **Testing** | Pytest & Pytest-Mock | Fast, automated local unit test checks. |

---

## 6. Setup & Local Run Instructions

### Prerequisites
- Node.js 18+ (npm 9+)
- Python 3.10+
- Etherscan API Key
- Anthropic API Key

### A. Backend Setup
1. Navigate to the backend directory:
   ```bash
   cd backend
   ```
2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\Activate.ps1
   # macOS/Linux:
   source .venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Set up environment variables:
   Create a `.env` file from the example template:
   ```bash
   cp .env.example .env
   ```
   Add your `ANTHROPIC_API_KEY` and `ETHERSCAN_API_KEY`.
5. Run database migrations:
   ```bash
   alembic upgrade head
   ```
6. Start the server:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
   The backend documentation will be accessible at `http://localhost:8000/docs`.

### B. Frontend Setup
1. Navigate to the frontend directory:
   ```bash
   cd ../frontend
   ```
2. Install dependencies:
   ```bash
   npm install
   ```
3. Set up environment variables:
   Create a `.env.local` file from the template:
   ```bash
   cp .env.example .env.local
   ```
   Set `NEXT_PUBLIC_API_URL=http://localhost:8000`.
4. Launch development server:
   ```bash
   npm run dev
   ```
   The application will run at `http://localhost:3000`.

---

## 7. Screenshots Section

*(Placeholders: Add real-world running application images here)*

*   **Landing Console Workspace**: `[Screenshot: Landing page with seed address search box, system specs, and demo profiles]`
*   **Forensic Report Dashboard**: `[Screenshot: Interactive dual-panel layout showing text compliance report and Cytoscape.js transaction multigraph]`
*   **Compliance Chat Drawer**: `[Screenshot: Slide-out chat sidebar with clickable EVM wallet highlight links and Etherscan transaction anchors]`
*   **Historical Trace Logs**: `[Screenshot: Investigation history listing aggregate risk profiles and completion status tags]`

---

## 8. Disclaimer

> [!WARNING]
> **Educational and Portfolio Project**: This application is built as an educational demonstration of blockchain forensic patterns and agentic reasoning. It is **not** a certified AML compliance tool, is not audited for enterprise security, and should not be used for production compliance reporting.
> All sanctioned entity addresses, mixer signatures, and test labels are mock markers pulled from public sources for demo visualization purposes.
