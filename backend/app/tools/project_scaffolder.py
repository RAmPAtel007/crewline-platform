import os
import re
import json
import logging
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional

logger = logging.getLogger("crewline.scaffolder")

# A framework project scaffold writes 3-8 template files, so only run it when the
# user clearly asks for a new project. Words like "bootstrap" (CSS) or "react app"
# ("fix my react app") on their own must not trigger it.
_EXPLICIT_SCAFFOLD = re.compile(
    r"\b(scaffold\w*|boilerplate|starter template|npm create|npx create|create-react-app|create-next-app|create vite)\b",
    re.I,
)
_NEW_FRAMEWORK_PROJECT = re.compile(
    r"\b(new|create|start|set\s?up|init(?:ialize)?|bootstrap|generate|make)\b[^.\n]{0,30}?"
    r"\b(react|vite|next(?:\.js|js)?|fastapi|vue(?:\.js)?|express|node)\b[^.\n]{0,25}?"
    r"\b(app|application|project|template|starter|base)\b",
    re.I,
)


def wants_new_project_scaffold(task_desc: str) -> bool:
    """True only when the request explicitly asks for a new framework project."""
    text = task_desc or ""
    return bool(_EXPLICIT_SCAFFOLD.search(text) or _NEW_FRAMEWORK_PROJECT.search(text))


def detect_framework_target(task_desc: str) -> str:
    """Detects the target project framework or template from task description."""
    t = task_desc.lower()

    if any(k in t for k in ["react", "vite", "npm create", "create react app", "cra"]):
        return "react_vite"
    if any(k in t for k in ["next", "nextjs", "next.js"]):
        return "nextjs"
    if any(k in t for k in ["express", "node backend", "node server", "node api"]):
        return "node_express"
    if any(k in t for k in ["fastapi", "python api", "python backend"]):
        return "python_fastapi"
    if any(k in t for k in ["vue", "vuejs", "vue.js"]):
        return "vue"
    if any(k in t for k in ["html", "landing page", "static website"]):
        return "html_starter"

    return "generic_app"


def scaffold_react_vite_project(repo_path: Path, task_desc: str) -> List[str]:
    """Generates a complete, functional React + Vite base project with clean architecture."""
    created_files = []

    # 1. package.json
    package_json = {
        "name": "react-app",
        "private": True,
        "version": "0.1.0",
        "type": "module",
        "scripts": {
            "dev": "vite",
            "build": "vite build",
            "preview": "vite preview"
        },
        "dependencies": {
            "react": "^18.3.1",
            "react-dom": "^18.3.1",
            "lucide-react": "^0.468.0"
        },
        "devDependencies": {
            "@vitejs/plugin-react": "^4.3.4",
            "vite": "^5.4.11"
        }
    }
    p_path = repo_path / "package.json"
    p_path.write_text(json.dumps(package_json, indent=2) + "\n", encoding="utf-8")
    created_files.append("package.json")

    # 2. vite.config.js
    vite_config = """import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000
  }
})
"""
    (repo_path / "vite.config.js").write_text(vite_config, encoding="utf-8")
    created_files.append("vite.config.js")

    # 3. index.html
    index_html = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>React Application</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.jsx"></script>
  </body>
</html>
"""
    (repo_path / "index.html").write_text(index_html, encoding="utf-8")
    created_files.append("index.html")

    # 4. src directory
    src_dir = repo_path / "src"
    src_dir.mkdir(parents=True, exist_ok=True)

    # 5. src/main.jsx
    main_jsx = """import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
"""
    (src_dir / "main.jsx").write_text(main_jsx, encoding="utf-8")
    created_files.append("src/main.jsx")

    # 6. src/App.jsx
    app_jsx = """import { useState } from 'react'
import './App.css'

export default function App() {
  const [count, setCount] = useState(0)

  return (
    <div className="app-container">
      <header className="app-header">
        <h1>React Application</h1>
        <p className="subtitle">Created with Crewline Autonomous Engineering Platform</p>
      </header>

      <main className="card">
        <button onClick={() => setCount((c) => c + 1)}>
          Count is {count}
        </button>
        <p>Edit <code>src/App.jsx</code> to build out your components and features.</p>
      </main>
    </div>
  )
}
"""
    (src_dir / "App.jsx").write_text(app_jsx, encoding="utf-8")
    created_files.append("src/App.jsx")

    # 7. src/index.css
    index_css = """:root {
  font-family: Inter, system-ui, Avenir, Helvetica, Arial, sans-serif;
  line-height: 1.5;
  font-weight: 400;
  color-scheme: light dark;
  color: rgba(255, 255, 255, 0.87);
  background-color: #0f172a;
}

body {
  margin: 0;
  display: flex;
  place-items: center;
  min-width: 320px;
  min-height: 100vh;
}
"""
    (src_dir / "index.css").write_text(index_css, encoding="utf-8")
    created_files.append("src/index.css")

    # 8. src/App.css
    app_css = """.app-container {
  max-width: 1280px;
  margin: 0 auto;
  padding: 2rem;
  text-align: center;
}

.app-header h1 {
  font-size: 2.5rem;
  color: #38bdf8;
  margin-bottom: 0.5rem;
}

.subtitle {
  color: #94a3b8;
  font-size: 1rem;
}

.card {
  padding: 2em;
  background: #1e293b;
  border-radius: 16px;
  margin-top: 2rem;
  box-shadow: 0 4px 6px -1px rgb(0 0 0 / 0.1);
}

button {
  border-radius: 8px;
  border: 1px solid transparent;
  padding: 0.6em 1.2em;
  font-size: 1em;
  font-weight: 600;
  font-family: inherit;
  background-color: #2563eb;
  color: white;
  cursor: pointer;
  transition: background-color 0.25s;
}

button:hover {
  background-color: #1d4ed8;
}
"""
    (src_dir / "App.css").write_text(app_css, encoding="utf-8")
    created_files.append("src/App.css")

    # 9. README.md
    readme = f"""# React Base Application

This React project was scaffolded autonomously by Crewline.

## Getting Started

```bash
# 1. Install dependencies
npm install

# 2. Start development server
npm run dev
```

## Task Objective
{task_desc}
"""
    (repo_path / "README.md").write_text(readme, encoding="utf-8")
    created_files.append("README.md")

    return created_files


def scaffold_fastapi_project(repo_path: Path, task_desc: str) -> List[str]:
    """Generates a complete FastAPI backend project."""
    created_files = []

    # 1. requirements.txt
    reqs = "fastapi>=0.115.0\nuvicorn>=0.30.0\npydantic>=2.0.0\npytest>=8.0.0\nhttpx>=0.27.0\n"
    (repo_path / "requirements.txt").write_text(reqs, encoding="utf-8")
    created_files.append("requirements.txt")

    # 2. main.py
    main_py = """from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Crewline Scaffolded API", version="1.0.0")

class HealthResponse(BaseModel):
    status: str
    message: str

@app.get("/", response_model=HealthResponse)
def root():
    return {"status": "online", "message": "API service operational"}
"""
    (repo_path / "main.py").write_text(main_py, encoding="utf-8")
    created_files.append("main.py")

    # 3. test_main.py
    test_py = """from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_root_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "online"
"""
    (repo_path / "test_main.py").write_text(test_py, encoding="utf-8")
    created_files.append("test_main.py")

    return created_files


def scaffold_project(repo_path: str, task_desc: str) -> Tuple[bool, str, List[str]]:
    """
    Scaffolds project templates on disk matching task specifications.
    Returns (success: bool, message: str, created_files: List[str]).
    """
    path = Path(repo_path).resolve()
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)

    framework = detect_framework_target(task_desc)
    logger.info(f"Project Scaffolder detected framework target: {framework} in {path}")

    created = []
    if framework == "react_vite":
        created = scaffold_react_vite_project(path, task_desc)
        msg = f"Successfully scaffolded complete React + Vite project with {len(created)} files."
    elif framework == "python_fastapi":
        created = scaffold_fastapi_project(path, task_desc)
        msg = f"Successfully scaffolded FastAPI project with {len(created)} files."
    else:
        # Default web starter
        created = scaffold_react_vite_project(path, task_desc)
        msg = f"Successfully scaffolded web project structure with {len(created)} files."

    # Stage created files in git
    try:
        subprocess.run(["git", "add", "-A"], cwd=str(path), capture_output=True, text=True)
    except Exception as e:
        logger.warning(f"Git add failed after scaffolding: {e}")

    return True, msg, created

