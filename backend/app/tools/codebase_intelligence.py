import os
import re
import ast
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple, Set

IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".next",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
    ".pio",
    "coverage",
    ".idea",
    ".vscode",
}

CODE_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".c",
    ".cpp",
    ".h",
    ".hpp",
    ".json",
    ".md",
    ".txt",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".html",
    ".css",
    ".ino",
}


class CodeSymbol:
    """Represents a code symbol (class, function, method, interface, etc.)."""

    def __init__(
        self,
        name: str,
        kind: str,
        file_path: str,
        start_line: int,
        end_line: int,
        signature: str = "",
        docstring: Optional[str] = None,
        container: Optional[str] = None,
    ):
        self.name = name
        self.kind = kind  # "class", "function", "method", "interface", "type", "struct"
        self.file_path = file_path
        self.start_line = start_line
        self.end_line = end_line
        self.signature = signature or name
        self.docstring = docstring or ""
        self.container = container or ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "file_path": self.file_path,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "signature": self.signature,
            "docstring": self.docstring,
            "container": self.container,
        }

    def __repr__(self) -> str:
        return f"<Symbol {self.kind} {self.name} ({self.file_path}:{self.start_line})>"


class CodebaseIntelligence:
    """
    Multi-File Repository Indexing & Codebase Intelligence engine.
    Provides AST symbol indexing, file tree exploration, symbol search,
    grep pattern searching, and smart context synthesis.
    """

    def __init__(self, repo_path: str):
        self.repo_path = Path(repo_path).resolve()
        self._symbols_cache: Optional[List[CodeSymbol]] = None
        self._tree_cache: Optional[Dict[str, Any]] = None

    def get_file_list(self) -> List[Path]:
        """Returns all allowed code files in the repository."""
        if not self.repo_path.exists():
            return []

        all_files: List[Path] = []
        for root, dirs, files in os.walk(self.repo_path):
            dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]
            for f in files:
                f_path = Path(root) / f
                is_allowed = (
                    f_path.suffix.lower() in CODE_EXTENSIONS
                    or f in {"Makefile", "Dockerfile", "CMakeLists.txt", "platformio.ini", "Procfile", "LICENSE"}
                    or (not f_path.suffix and not f.startswith("."))
                )
                if is_allowed:
                    all_files.append(f_path)
        return sorted(all_files)

    def get_file_tree(self, max_depth: int = 4) -> Dict[str, Any]:
        """
        Builds a hierarchical tree representation and formatted ASCII tree of the repo.
        """
        if self._tree_cache is not None:
            return self._tree_cache

        files = self.get_file_list()
        tree_dict: Dict[str, Any] = {"name": self.repo_path.name, "type": "directory", "children": {}}
        ascii_lines: List[str] = [f"{self.repo_path.name}/"]

        for f_path in files:
            rel = f_path.relative_to(self.repo_path)
            parts = rel.parts
            curr = tree_dict["children"]
            for i, part in enumerate(parts):
                is_file = (i == len(parts) - 1)
                if part not in curr:
                    if is_file:
                        try:
                            line_count = len(f_path.read_text(encoding="utf-8", errors="ignore").splitlines())
                        except Exception:
                            line_count = 0
                        curr[part] = {
                            "name": part,
                            "type": "file",
                            "rel_path": str(rel).replace("\\", "/"),
                            "size_bytes": f_path.stat().st_size if f_path.exists() else 0,
                            "line_count": line_count,
                        }
                    else:
                        curr[part] = {"name": part, "type": "directory", "children": {}}
                if not is_file:
                    curr = curr[part]["children"]

        # Build clean visual ASCII representation
        def _render_ascii(node_dict: Dict[str, Any], prefix: str = "", depth: int = 0):
            if depth >= max_depth:
                return
            items = sorted(node_dict.items(), key=lambda x: (x[1]["type"] == "file", x[0]))
            for idx, (name, val) in enumerate(items):
                is_last = (idx == len(items) - 1)
                connector = "\\-- " if is_last else "|-- "
                sub_prefix = "    " if is_last else "|   "

                if val["type"] == "directory":
                    ascii_lines.append(f"{prefix}{connector}{name}/")
                    _render_ascii(val["children"], prefix + sub_prefix, depth + 1)
                else:
                    lines_label = f" ({val.get('line_count', 0)} lines)"
                    ascii_lines.append(f"{prefix}{connector}{name}{lines_label}")

        _render_ascii(tree_dict["children"])

        result = {
            "root": str(self.repo_path),
            "total_files": len(files),
            "tree_structure": tree_dict,
            "ascii_tree": "\n".join(ascii_lines),
        }
        self._tree_cache = result
        return result

    def extract_python_symbols(self, file_path: Path, rel_path: str) -> List[CodeSymbol]:
        """Parses Python file using built-in AST to extract classes, functions, and methods."""
        symbols: List[CodeSymbol] = []
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(content, filename=str(file_path))
        except Exception:
            return symbols

        file_lines = content.splitlines()

        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                doc = ast.get_docstring(node) or ""
                end_line = getattr(node, "end_lineno", node.lineno)
                sig = f"class {node.name}"
                if node.bases:
                    bases_names = [ast.unparse(b) for b in node.bases if hasattr(ast, "unparse")]
                    if bases_names:
                        sig += f"({', '.join(bases_names)})"

                symbols.append(
                    CodeSymbol(
                        name=node.name,
                        kind="class",
                        file_path=rel_path,
                        start_line=node.lineno,
                        end_line=end_line,
                        signature=sig,
                        docstring=doc.strip().split("\n")[0] if doc else "",
                    )
                )

                # Extract methods within class
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        method_doc = ast.get_docstring(sub) or ""
                        method_end = getattr(sub, "end_lineno", sub.lineno)
                        prefix = "async def " if isinstance(sub, ast.AsyncFunctionDef) else "def "
                        method_line = file_lines[sub.lineno - 1].strip() if sub.lineno <= len(file_lines) else f"{prefix}{sub.name}(...)"
                        method_sig = method_line.rstrip(":")

                        symbols.append(
                            CodeSymbol(
                                name=f"{node.name}.{sub.name}",
                                kind="method",
                                file_path=rel_path,
                                start_line=sub.lineno,
                                end_line=method_end,
                                signature=method_sig,
                                docstring=method_doc.strip().split("\n")[0] if method_doc else "",
                                container=node.name,
                            )
                        )

            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                func_doc = ast.get_docstring(node) or ""
                end_line = getattr(node, "end_lineno", node.lineno)
                prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
                func_line = file_lines[node.lineno - 1].strip() if node.lineno <= len(file_lines) else f"{prefix}{node.name}(...)"
                func_sig = func_line.rstrip(":")

                symbols.append(
                    CodeSymbol(
                        name=node.name,
                        kind="function",
                        file_path=rel_path,
                        start_line=node.lineno,
                        end_line=end_line,
                        signature=func_sig,
                        docstring=func_doc.strip().split("\n")[0] if func_doc else "",
                    )
                )

        return symbols

    def extract_js_ts_symbols(self, file_path: Path, rel_path: str) -> List[CodeSymbol]:
        """Extracts JavaScript and TypeScript functions, classes, interfaces, and types."""
        symbols: List[CodeSymbol] = []
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return symbols

        lines = content.splitlines()

        # Regular expressions for JS/TS constructs
        class_regex = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z0-9_$]+)")
        func_regex = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([A-Za-z0-9_$]+)\s*\(")
        arrow_func_regex = re.compile(r"^\s*(?:export\s+)?const\s+([A-Za-z0-9_$]+)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>")
        interface_regex = re.compile(r"^\s*(?:export\s+)?interface\s+([A-Za-z0-9_$]+)")
        type_regex = re.compile(r"^\s*(?:export\s+)?type\s+([A-Za-z0-9_$]+)\s*=")

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()

            m_class = class_regex.match(stripped)
            if m_class:
                symbols.append(CodeSymbol(
                    name=m_class.group(1),
                    kind="class",
                    file_path=rel_path,
                    start_line=idx,
                    end_line=idx,
                    signature=stripped.rstrip("{").strip()
                ))
                continue

            m_func = func_regex.match(stripped)
            if m_func:
                symbols.append(CodeSymbol(
                    name=m_func.group(1),
                    kind="function",
                    file_path=rel_path,
                    start_line=idx,
                    end_line=idx,
                    signature=stripped.rstrip("{").strip()
                ))
                continue

            m_arrow = arrow_func_regex.match(stripped)
            if m_arrow:
                symbols.append(CodeSymbol(
                    name=m_arrow.group(1),
                    kind="function",
                    file_path=rel_path,
                    start_line=idx,
                    end_line=idx,
                    signature=stripped.rstrip("{").strip()
                ))
                continue

            m_iface = interface_regex.match(stripped)
            if m_iface:
                symbols.append(CodeSymbol(
                    name=m_iface.group(1),
                    kind="interface",
                    file_path=rel_path,
                    start_line=idx,
                    end_line=idx,
                    signature=stripped.rstrip("{").strip()
                ))
                continue

            m_type = type_regex.match(stripped)
            if m_type:
                symbols.append(CodeSymbol(
                    name=m_type.group(1),
                    kind="type",
                    file_path=rel_path,
                    start_line=idx,
                    end_line=idx,
                    signature=stripped.rstrip(";").strip()
                ))

        return symbols

    def extract_c_cpp_symbols(self, file_path: Path, rel_path: str) -> List[CodeSymbol]:
        """Extracts C/C++/Embedded functions and structs."""
        symbols: List[CodeSymbol] = []
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return symbols

        lines = content.splitlines()
        func_regex = re.compile(r"^\s*(?:[A-Za-z0-9_&*]+\s+)+([A-Za-z0-9_]+)\s*\([^;]*\)\s*\{?$")
        struct_regex = re.compile(r"^\s*(?:typedef\s+)?struct\s+([A-Za-z0-9_]+)")

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if struct_regex.match(stripped):
                m = struct_regex.match(stripped)
                symbols.append(CodeSymbol(
                    name=m.group(1),
                    kind="struct",
                    file_path=rel_path,
                    start_line=idx,
                    end_line=idx,
                    signature=stripped.rstrip("{").strip()
                ))
            elif func_regex.match(stripped) and not stripped.startswith("if") and not stripped.startswith("while"):
                m = func_regex.match(stripped)
                name = m.group(1)
                if name not in {"main", "for", "switch", "catch"}:
                    symbols.append(CodeSymbol(
                        name=name,
                        kind="function",
                        file_path=rel_path,
                        start_line=idx,
                        end_line=idx,
                        signature=stripped.rstrip("{").strip()
                    ))

        return symbols

    def index_repository_symbols(self, force_refresh: bool = False) -> List[CodeSymbol]:
        """Scans all repository code files and builds the full symbol index."""
        if self._symbols_cache is not None and not force_refresh:
            return self._symbols_cache

        files = self.get_file_list()
        all_symbols: List[CodeSymbol] = []

        for f_path in files:
            rel = str(f_path.relative_to(self.repo_path)).replace("\\", "/")
            suffix = f_path.suffix.lower()

            if suffix == ".py":
                all_symbols.extend(self.extract_python_symbols(f_path, rel))
            elif suffix in {".js", ".jsx", ".ts", ".tsx"}:
                all_symbols.extend(self.extract_js_ts_symbols(f_path, rel))
            elif suffix in {".c", ".cpp", ".h", ".hpp", ".ino"}:
                all_symbols.extend(self.extract_c_cpp_symbols(f_path, rel))

        self._symbols_cache = all_symbols
        return all_symbols

    def search_symbols(
        self,
        query: str,
        kind: Optional[str] = None,
        limit: int = 15,
    ) -> List[Dict[str, Any]]:
        """
        Searches symbol index for matching classes, functions, or interfaces.
        Supports fuzzy name matching and filter by symbol kind.
        """
        symbols = self.index_repository_symbols()
        if not query.strip():
            results = symbols[:limit]
            return [s.to_dict() for s in results]

        q = query.lower().strip()
        matched: List[Tuple[int, CodeSymbol]] = []

        for s in symbols:
            if kind and s.kind.lower() != kind.lower():
                continue

            name_lower = s.name.lower()
            sig_lower = s.signature.lower()
            score = 0

            if name_lower == q:
                score = 100
            elif name_lower.endswith(f".{q}"):
                score = 90
            elif q in name_lower:
                score = 70
            elif q in sig_lower:
                score = 40
            elif s.docstring and q in s.docstring.lower():
                score = 20

            if score > 0:
                matched.append((score, s))

        matched.sort(key=lambda x: x[0], reverse=True)
        return [item[1].to_dict() for item in matched[:limit]]

    def search_codebase(
        self,
        query: str,
        is_regex: bool = False,
        case_sensitive: bool = False,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """
        Grep / pattern search across code files in the repository.
        Returns line numbers, content, and file paths.
        """
        files = self.get_file_list()
        results: List[Dict[str, Any]] = []

        if not query:
            return results

        flags = 0 if case_sensitive else re.IGNORECASE
        pattern = re.compile(query if is_regex else re.escape(query), flags)

        for f_path in files:
            rel = str(f_path.relative_to(self.repo_path)).replace("\\", "/")
            try:
                content = f_path.read_text(encoding="utf-8", errors="ignore")
                lines = content.splitlines()
                for idx, line in enumerate(lines, start=1):
                    if pattern.search(line):
                        # Extract 1 line context before and after
                        start_ctx = max(0, idx - 2)
                        end_ctx = min(len(lines), idx + 1)
                        context = [
                            {"line": i + 1, "text": lines[i]}
                            for i in range(start_ctx, end_ctx)
                        ]
                        results.append({
                            "file_path": rel,
                            "line_number": idx,
                            "line_content": line.strip(),
                            "context": context,
                        })
                        if len(results) >= limit:
                            return results
            except Exception:
                continue

        return results

    def read_file_snippet(
        self,
        rel_file_path: str,
        start_line: int = 1,
        end_line: Optional[int] = None,
        max_lines: int = 150,
    ) -> Dict[str, Any]:
        """
        Reads a specific file range with line numbers formatted for agent inspection.
        """
        clean_rel = rel_file_path.strip().lstrip("/\\")
        target_file = (self.repo_path / clean_rel).resolve()

        if not target_file.exists():
            return {
                "success": False,
                "error": f"File '{clean_rel}' not found in repository.",
                "file_path": clean_rel,
                "content": "",
            }

        try:
            content = target_file.read_text(encoding="utf-8", errors="ignore")
            all_lines = content.splitlines()
            total_lines = len(all_lines)

            s_line = max(1, start_line)
            e_line = min(total_lines, end_line if end_line else (s_line + max_lines - 1))

            formatted_snippet: List[str] = []
            for num in range(s_line, e_line + 1):
                formatted_snippet.append(f"{num:4d} | {all_lines[num - 1]}")

            return {
                "success": True,
                "file_path": clean_rel,
                "total_lines": total_lines,
                "start_line": s_line,
                "end_line": e_line,
                "formatted_snippet": "\n".join(formatted_snippet),
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"Failed to read file: {e}",
                "file_path": clean_rel,
                "content": "",
            }

    def get_task_relevant_context(self, task_description: str) -> Dict[str, Any]:
        """
        Analyzes the task prompt, indexes the codebase, and synthesizes the exact
        high-value context needed for Planner and Coder agents without token bloat.
        """
        tree_info = self.get_file_tree(max_depth=3)
        symbols = self.index_repository_symbols()

        # 1. Identify explicitly mentioned files (e.g. "calc.py", "auth.ts")
        files = self.get_file_list()
        file_names = {f.name.lower(): f for f in files}
        rel_paths = {str(f.relative_to(self.repo_path)).replace("\\", "/").lower(): f for f in files}

        task_lower = task_description.lower()
        matched_files: Set[Path] = set()

        for fname, fpath in file_names.items():
            if re.search(rf"\b{re.escape(fname)}\b", task_lower):
                matched_files.add(fpath)

        for rel, fpath in rel_paths.items():
            if rel in task_lower:
                matched_files.add(fpath)

        # 2. Extract potential symbol references (e.g. "divide", "UserModel", "calculate")
        words = re.findall(r"[A-Za-z_][A-Za-z0-9_]+", task_description)
        for word in words:
            if len(word) >= 3 and word.lower() not in {"the", "and", "for", "new", "file", "with", "name", "make", "add", "fix", "properly", "when"}:
                matched = self.search_symbols(word, limit=3)
                for m in matched:
                    sym_file = (self.repo_path / m["file_path"]).resolve()
                    if sym_file.exists():
                        matched_files.add(sym_file)

        # Fallback: if no files specifically matched and repository is small (<= 5 files), include all
        if not matched_files and len(files) <= 5:
            matched_files = set(files)

        # Format symbols summary table
        symbol_summary_lines: List[str] = []
        for s in symbols[:30]:
            container_str = f" in {s.container}" if s.container else ""
            symbol_summary_lines.append(f"  - {s.kind.upper()}: {s.name}{container_str} [{s.file_path}:{s.start_line}] -> `{s.signature}`")

        # Read contents of relevant target files
        target_file_snippets: Dict[str, str] = {}
        for f in matched_files:
            rel = str(f.relative_to(self.repo_path)).replace("\\", "/")
            try:
                target_file_snippets[rel] = f.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                pass

        return {
            "total_files": len(files),
            "total_symbols": len(symbols),
            "ascii_tree": tree_info["ascii_tree"],
            "symbols_summary": "\n".join(symbol_summary_lines),
            "matched_files": [str(f.relative_to(self.repo_path)).replace("\\", "/") for f in matched_files],
            "target_files_content": target_file_snippets,
        }
