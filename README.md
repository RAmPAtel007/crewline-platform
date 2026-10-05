# Crewline

> **Autonomous Multi-Agent Software Engineering Platform**

A safe, observable pipeline where AI agents plan, write, test, review, and ship code — including real embedded firmware validated on physical hardware — with humans stepping in only when needed.

---

## 📁 Repository Structure

```
Crewline/
├── backend/
│   ├── app/
│   │   ├── api/             # FastAPI REST & WebSocket routers
│   │   ├── agents/          # Planner, Coder, Tester, Reviewer agents
│   │   ├── orchestrator/    # LangGraph deterministic state machine
│   │   ├── tools/           # Git patch engine, Tree-sitter AST, Gemini client
│   │   ├── schemas/         # Pydantic data schemas
│   │   ├── db/              # SQLAlchemy models & Postgres repository
│   │   └── sandbox/         # Docker test runner & Hardware (ESP32) runner
│   ├── tests/               # Backend unit & integration tests
│   ├── requirements.txt     # Python backend dependencies
│   └── .env.example         # Environment variables template
├── frontend/                # Next.js live dashboard
├── hardware/                # PlatformIO firmware templates & test rig
├── docker-compose.yml       # Local PostgreSQL & Redis infrastructure
└── README.md
```
