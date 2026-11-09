"use client";

import React, { useState, useEffect } from "react";
import {
  FolderTree,
  Search,
  FileCode,
  Code2,
  Folder,
  FolderOpen,
  ChevronRight,
  ChevronDown,
  Copy,
  Check,
  X,
  RefreshCw,
  FileText,
  Filter,
  Eye,
  Layers,
  Sparkles,
} from "lucide-react";

interface CodebaseExplorerDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  activeRepo: string;
}

type TabType = "tree" | "symbols" | "search" | "viewer";

interface TreeNode {
  name: string;
  type: "file" | "directory";
  rel_path?: string;
  line_count?: number;
  size_bytes?: number;
  children?: Record<string, TreeNode>;
}

interface SymbolItem {
  name: string;
  kind: string;
  file_path: string;
  start_line: number;
  end_line: number;
  signature?: string;
  docstring?: string;
  container?: string;
}

interface SearchMatch {
  file: string;
  line_number: number;
  line_content: string;
  context_before?: string[];
  context_after?: string[];
}

export function CodebaseExplorerDrawer({
  isOpen,
  onClose,
  activeRepo,
}: CodebaseExplorerDrawerProps) {
  const [activeTab, setActiveTab] = useState<TabType>("tree");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Tree State
  const [treeData, setTreeData] = useState<TreeNode | null>(null);
  const [asciiTree, setAsciiTree] = useState<string>("");
  const [totalFiles, setTotalFiles] = useState<number>(0);
  const [expandedFolders, setExpandedFolders] = useState<Record<string, boolean>>({});
  const [showAscii, setShowAscii] = useState(false);

  // Symbols State
  const [symbols, setSymbols] = useState<SymbolItem[]>([]);
  const [symbolQuery, setSymbolQuery] = useState("");
  const [symbolKind, setSymbolKind] = useState<string>("all");

  // Search State
  const [searchPattern, setSearchPattern] = useState("");
  const [isRegex, setIsRegex] = useState(false);
  const [caseSensitive, setCaseSensitive] = useState(false);
  const [searchResults, setSearchResults] = useState<SearchMatch[]>([]);
  const [totalSearchMatches, setTotalSearchMatches] = useState(0);

  // File Viewer State
  const [selectedFilePath, setSelectedFilePath] = useState<string | null>(null);
  const [fileSnippet, setFileSnippet] = useState<{
    snippet: string;
    start_line: number;
    end_line: number;
    total_lines: number;
  } | null>(null);
  const [copied, setCopied] = useState(false);

  const backendUrl = process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";

  // Load File Tree
  const fetchFileTree = async () => {
    if (!activeRepo) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(
        `${backendUrl}/api/codebase/tree?repo_path=${encodeURIComponent(activeRepo)}&max_depth=6`
      );
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Failed to fetch file tree.");
      }
      const data = await res.json();
      setTreeData(data.tree_structure);
      setAsciiTree(data.ascii_tree || "");
      setTotalFiles(data.total_files || 0);
    } catch (e: any) {
      setError(e.message || "Failed to explore tree.");
    } finally {
      setLoading(false);
    }
  };

  // Load Symbols
  const fetchSymbols = async (q = "", kind = "all") => {
    if (!activeRepo) return;
    setLoading(true);
    setError(null);
    try {
      let url = `${backendUrl}/api/codebase/symbols?repo_path=${encodeURIComponent(activeRepo)}&limit=50`;
      if (q.trim()) url += `&query=${encodeURIComponent(q.trim())}`;
      if (kind && kind !== "all") url += `&kind=${encodeURIComponent(kind)}`;

      const res = await fetch(url);
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Failed to fetch symbols.");
      }
      const data = await res.json();
      setSymbols(data || []);
    } catch (e: any) {
      setError(e.message || "Failed to fetch symbols.");
    } finally {
      setLoading(false);
    }
  };

  // Perform Grep Search
  const handleSearchCodebase = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!searchPattern.trim() || !activeRepo) return;
    setLoading(true);
    setError(null);
    try {
      const url = `${backendUrl}/api/codebase/search?repo_path=${encodeURIComponent(
        activeRepo
      )}&query=${encodeURIComponent(
        searchPattern
      )}&is_regex=${isRegex}&case_sensitive=${caseSensitive}&limit=40`;
      const res = await fetch(url);
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Grep search failed.");
      }
      const data = await res.json();
      setSearchResults(data.matches || []);
      setTotalSearchMatches(data.total_matches || 0);
    } catch (e: any) {
      setError(e.message || "Search failed.");
    } finally {
      setLoading(false);
    }
  };

  // Load File Snippet
  const loadFileSnippet = async (relPath: string, startLine = 1, endLine?: number) => {
    if (!activeRepo || !relPath) return;
    setLoading(true);
    setError(null);
    setSelectedFilePath(relPath);
    try {
      let url = `${backendUrl}/api/codebase/snippet?repo_path=${encodeURIComponent(
        activeRepo
      )}&file_path=${encodeURIComponent(relPath)}&start_line=${startLine}`;
      if (endLine) url += `&end_line=${endLine}`;

      const res = await fetch(url);
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Failed to load snippet.");
      }
      const data = await res.json();
      setFileSnippet(data);
      setActiveTab("viewer");
    } catch (e: any) {
      setError(e.message || "Failed to read file.");
    } finally {
      setLoading(false);
    }
  };

  // Fetch initial data when opened
  useEffect(() => {
    if (isOpen) {
      fetchFileTree();
      fetchSymbols();
    }
  }, [isOpen, activeRepo]);

  if (!isOpen) return null;

  const toggleFolder = (pathKey: string) => {
    setExpandedFolders((prev) => ({
      ...prev,
      [pathKey]: !prev[pathKey],
    }));
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  // Recursive Tree Node Renderer
  const renderTreeNode = (name: string, node: TreeNode, currentPath = "") => {
    const fullPath = currentPath ? `${currentPath}/${name}` : name;
    const isDir = node.type === "directory";
    const isExpanded = expandedFolders[fullPath] ?? true;

    if (isDir) {
      const childrenEntries = Object.entries(node.children || {});
      return (
        <div key={fullPath} className="ml-2 select-none">
          <div
            onClick={() => toggleFolder(fullPath)}
            className="flex items-center gap-1.5 py-1 px-1.5 rounded-lg hover:bg-slate-100 cursor-pointer text-slate-700 text-xs font-semibold group transition-colors"
          >
            {isExpanded ? (
              <ChevronDown className="w-3.5 h-3.5 text-slate-400 group-hover:text-slate-600 shrink-0" />
            ) : (
              <ChevronRight className="w-3.5 h-3.5 text-slate-400 group-hover:text-slate-600 shrink-0" />
            )}
            {isExpanded ? (
              <FolderOpen className="w-3.5 h-3.5 text-amber-500 shrink-0" />
            ) : (
              <Folder className="w-3.5 h-3.5 text-amber-500 shrink-0" />
            )}
            <span className="truncate">{name}</span>
            <span className="text-[10px] text-slate-400 font-normal ml-auto">
              {childrenEntries.length} items
            </span>
          </div>

          {isExpanded && (
            <div className="border-l border-slate-200/80 ml-3 pl-1.5 space-y-0.5">
              {childrenEntries.map(([childName, childNode]) =>
                renderTreeNode(childName, childNode, fullPath)
              )}
            </div>
          )}
        </div>
      );
    }

    // File Node
    return (
      <div
        key={fullPath}
        onClick={() => node.rel_path && loadFileSnippet(node.rel_path)}
        className={`flex items-center gap-2 py-1 px-2 rounded-lg cursor-pointer text-xs transition-colors group ${
          selectedFilePath === node.rel_path
            ? "bg-blue-50 text-blue-700 font-medium border border-blue-200/80"
            : "hover:bg-slate-100 text-slate-600"
        }`}
      >
        <FileCode className="w-3.5 h-3.5 text-blue-500 shrink-0" />
        <span className="truncate">{name}</span>
        {node.line_count !== undefined && (
          <span className="text-[10px] text-slate-400 font-mono ml-auto">
            {node.line_count} lines
          </span>
        )}
      </div>
    );
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-xs animate-in fade-in duration-150">
      <div
        className="w-full max-w-2xl bg-white border-l border-slate-200 h-full shadow-2xl flex flex-col animate-in slide-in-from-right duration-200"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-blue-600 text-white flex items-center justify-center shadow-sm shrink-0">
              <FolderTree className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <h3 className="font-bold text-slate-900 text-sm tracking-tight flex items-center gap-2">
                <span>Codebase Explorer</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-blue-100 text-blue-800 font-semibold">
                  {totalFiles} files
                </span>
              </h3>
              <p className="text-xs text-slate-500 font-mono truncate max-w-sm">
                {activeRepo}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => {
                fetchFileTree();
                fetchSymbols();
              }}
              disabled={loading}
              className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-500 hover:text-slate-800 transition-colors cursor-pointer"
              title="Refresh Codebase"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
            </button>
            <button
              onClick={onClose}
              className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-400 hover:text-slate-700 transition-colors cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="px-6 border-b border-slate-200 flex items-center gap-2 bg-white text-xs shrink-0">
          <button
            onClick={() => setActiveTab("tree")}
            className={`py-2.5 px-3 font-semibold border-b-2 flex items-center gap-1.5 transition-colors cursor-pointer ${
              activeTab === "tree"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <FolderTree className="w-3.5 h-3.5" />
            <span>File Tree</span>
          </button>

          <button
            onClick={() => setActiveTab("symbols")}
            className={`py-2.5 px-3 font-semibold border-b-2 flex items-center gap-1.5 transition-colors cursor-pointer ${
              activeTab === "symbols"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Code2 className="w-3.5 h-3.5" />
            <span>AST Symbols</span>
            <span className="px-1.5 py-0.2 rounded-full bg-slate-100 text-[10px] font-bold">
              {symbols.length}
            </span>
          </button>

          <button
            onClick={() => setActiveTab("search")}
            className={`py-2.5 px-3 font-semibold border-b-2 flex items-center gap-1.5 transition-colors cursor-pointer ${
              activeTab === "search"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Search className="w-3.5 h-3.5" />
            <span>Grep Search</span>
          </button>

          <button
            onClick={() => setActiveTab("viewer")}
            className={`py-2.5 px-3 font-semibold border-b-2 flex items-center gap-1.5 transition-colors cursor-pointer ml-auto ${
              activeTab === "viewer"
                ? "border-blue-600 text-blue-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Eye className="w-3.5 h-3.5" />
            <span>Viewer</span>
            {selectedFilePath && (
              <span className="truncate max-w-[120px] font-mono text-[10.5px] text-slate-400">
                ({selectedFilePath.split("/").pop()})
              </span>
            )}
          </button>
        </div>

        {/* Tab Contents */}
        <div className="flex-1 overflow-y-auto p-6">
          {error && (
            <div className="p-3 mb-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs">
              {error}
            </div>
          )}

          {/* TAB 1: FILE TREE */}
          {activeTab === "tree" && (
            <div className="space-y-4">
              <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                <span className="text-xs font-semibold text-slate-700">
                  Repository Hierarchy
                </span>
                <button
                  onClick={() => setShowAscii(!showAscii)}
                  className="text-xs font-medium text-blue-600 hover:text-blue-700 cursor-pointer"
                >
                  {showAscii ? "Show Folder View" : "View Prompt ASCII Tree"}
                </button>
              </div>

              {showAscii ? (
                <div className="relative bg-slate-900 rounded-xl p-4 text-emerald-400 font-mono text-xs overflow-x-auto shadow-inner leading-relaxed">
                  <button
                    onClick={() => copyToClipboard(asciiTree)}
                    className="absolute top-3 right-3 p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 transition-colors"
                    title="Copy ASCII Tree"
                  >
                    {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                  </button>
                  <pre>{asciiTree}</pre>
                </div>
              ) : (
                <div className="space-y-1">
                  {treeData?.children &&
                    Object.entries(treeData.children).map(([name, node]) =>
                      renderTreeNode(name, node)
                    )}
                </div>
              )}
            </div>
          )}

          {/* TAB 2: AST SYMBOLS */}
          {activeTab === "symbols" && (
            <div className="space-y-4">
              {/* Search & Filter Bar */}
              <div className="flex items-center gap-2">
                <div className="relative flex-1">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={symbolQuery}
                    onChange={(e) => {
                      setSymbolQuery(e.target.value);
                      fetchSymbols(e.target.value, symbolKind);
                    }}
                    placeholder="Search classes, functions, interfaces..."
                    className="w-full pl-8 pr-3 py-1.5 text-xs rounded-xl border border-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                </div>
                <select
                  value={symbolKind}
                  onChange={(e) => {
                    setSymbolKind(e.target.value);
                    fetchSymbols(symbolQuery, e.target.value);
                  }}
                  className="px-2.5 py-1.5 text-xs rounded-xl border border-slate-200 bg-white font-medium text-slate-700 cursor-pointer"
                >
                  <option value="all">All Kinds</option>
                  <option value="class">Classes</option>
                  <option value="function">Functions</option>
                  <option value="method">Methods</option>
                  <option value="interface">Interfaces</option>
                </select>
              </div>

              {/* Symbol Cards */}
              <div className="space-y-2">
                {symbols.length === 0 ? (
                  <p className="text-xs text-slate-400 text-center py-8">
                    No AST symbols match your query.
                  </p>
                ) : (
                  symbols.map((sym, idx) => (
                    <div
                      key={idx}
                      onClick={() =>
                        loadFileSnippet(sym.file_path, sym.start_line, sym.end_line)
                      }
                      className="p-3 rounded-xl border border-slate-200/80 hover:border-blue-400 hover:shadow-xs transition-all cursor-pointer bg-slate-50/50 hover:bg-white group"
                    >
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <div className="flex items-center gap-2">
                          <span
                            className={`text-[10px] font-bold px-1.5 py-0.5 rounded capitalize ${
                              sym.kind === "class"
                                ? "bg-purple-100 text-purple-800"
                                : sym.kind === "function"
                                ? "bg-blue-100 text-blue-800"
                                : "bg-emerald-100 text-emerald-800"
                            }`}
                          >
                            {sym.kind}
                          </span>
                          <span className="font-mono text-xs font-semibold text-slate-900 group-hover:text-blue-600 transition-colors">
                            {sym.name}
                          </span>
                        </div>
                        <span className="text-[10px] font-mono text-slate-400">
                          L{sym.start_line}-{sym.end_line}
                        </span>
                      </div>

                      {sym.signature && sym.signature !== sym.name && (
                        <p className="font-mono text-[11px] text-slate-600 truncate mb-1">
                          {sym.signature}
                        </p>
                      )}

                      <div className="flex items-center justify-between text-[10.5px] text-slate-400 font-mono">
                        <span className="truncate max-w-[300px]">
                          {sym.file_path}
                        </span>
                        <span className="text-blue-600 font-sans group-hover:underline flex items-center gap-0.5">
                          View Code <ChevronRight className="w-3 h-3" />
                        </span>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* TAB 3: GREP SEARCH */}
          {activeTab === "search" && (
            <div className="space-y-4">
              <form onSubmit={handleSearchCodebase} className="space-y-2">
                <div className="flex items-center gap-2">
                  <div className="relative flex-1">
                    <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      value={searchPattern}
                      onChange={(e) => setSearchPattern(e.target.value)}
                      placeholder="Grep pattern (e.g. def calculate, TODO, import)..."
                      className="w-full pl-8 pr-3 py-1.5 text-xs rounded-xl border border-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-500"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={loading || !searchPattern.trim()}
                    className="px-4 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs transition-colors cursor-pointer disabled:opacity-50"
                  >
                    Search
                  </button>
                </div>

                <div className="flex items-center gap-4 text-xs text-slate-600 px-1">
                  <label className="flex items-center gap-1.5 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={isRegex}
                      onChange={(e) => setIsRegex(e.target.checked)}
                      className="rounded text-blue-600"
                    />
                    <span>Regular Expression</span>
                  </label>
                  <label className="flex items-center gap-1.5 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={caseSensitive}
                      onChange={(e) => setCaseSensitive(e.target.checked)}
                      className="rounded text-blue-600"
                    />
                    <span>Case Sensitive</span>
                  </label>
                </div>
              </form>

              {/* Search Results */}
              <div className="space-y-2 pt-2">
                <div className="flex items-center justify-between text-xs text-slate-500 pb-1 border-b border-slate-100">
                  <span>Results ({totalSearchMatches} matches)</span>
                </div>

                {searchResults.length === 0 ? (
                  <p className="text-xs text-slate-400 text-center py-8">
                    {searchPattern
                      ? "No matches found in repository."
                      : "Enter a search term above and press Enter."}
                  </p>
                ) : (
                  searchResults.map((m, idx) => (
                    <div
                      key={idx}
                      onClick={() =>
                        loadFileSnippet(
                          m.file,
                          Math.max(1, m.line_number - 3),
                          m.line_number + 5
                        )
                      }
                      className="p-3 rounded-xl border border-slate-200 hover:border-blue-400 bg-slate-50 hover:bg-white cursor-pointer transition-all group"
                    >
                      <div className="flex items-center justify-between text-[11px] font-mono text-slate-500 mb-1">
                        <span className="font-semibold text-slate-800 truncate">
                          {m.file}
                        </span>
                        <span className="text-blue-600 font-bold">Line {m.line_number}</span>
                      </div>
                      <pre className="text-xs font-mono text-slate-800 bg-white p-2 rounded-lg border border-slate-100 overflow-x-auto">
                        <code>{m.line_content}</code>
                      </pre>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* TAB 4: FILE VIEWER */}
          {activeTab === "viewer" && (
            <div className="space-y-3">
              {selectedFilePath && fileSnippet ? (
                <>
                  <div className="flex items-center justify-between pb-2 border-b border-slate-200">
                    <div className="min-w-0">
                      <span className="font-mono text-xs font-bold text-slate-800 truncate block">
                        {selectedFilePath}
                      </span>
                      <span className="text-[11px] text-slate-400 font-mono">
                        Lines {fileSnippet.start_line} to {fileSnippet.end_line} of{" "}
                        {fileSnippet.total_lines}
                      </span>
                    </div>
                    <button
                      onClick={() => copyToClipboard(fileSnippet.snippet)}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-slate-200 hover:bg-slate-100 text-slate-600 text-xs font-medium transition-colors cursor-pointer"
                    >
                      {copied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                      <span>{copied ? "Copied" : "Copy"}</span>
                    </button>
                  </div>

                  <div className="bg-slate-900 rounded-xl p-4 font-mono text-xs overflow-x-auto shadow-inner text-slate-200 leading-relaxed max-h-[600px]">
                    <pre>
                      <code>{fileSnippet.snippet}</code>
                    </pre>
                  </div>
                </>
              ) : (
                <div className="text-center py-12 text-slate-400 space-y-2">
                  <FileText className="w-8 h-8 text-slate-300 mx-auto" />
                  <p className="text-xs">No file selected yet.</p>
                  <p className="text-[11px] text-slate-400">
                    Click any file in the File Tree or a symbol in AST Explorer to view code here.
                  </p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

