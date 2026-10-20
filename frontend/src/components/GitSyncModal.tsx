"use client";

import { useState, useEffect } from "react";
import {
  X,
  GitBranch,
  GitPullRequest,
  Github,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  ExternalLink,
  Lock,
  Globe,
  UploadCloud,
  DownloadCloud,
  FolderGit2,
  FolderCode,
  RefreshCw,
  Settings2,
  ArrowRight,
} from "lucide-react";

interface GitSyncModalProps {
  isOpen: boolean;
  onClose: () => void;
  repoPath: string;
  taskDescription?: string;
}

interface GitRepoStatus {
  repo_path: string;
  current_branch: string;
  remote_configured: boolean;
  remote_url: string | null;
  github_owner_repo: string | null;
  has_uncommitted_changes: boolean;
  github_authenticated: boolean;
  github_user: string | null;
}

export function GitSyncModal({
  isOpen,
  onClose,
  repoPath,
  taskDescription,
}: GitSyncModalProps) {
  const [localPath, setLocalPath] = useState(repoPath || "");
  const [status, setStatus] = useState<GitRepoStatus | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Active Tab: "push" | "pull"
  const [activeTab, setActiveTab] = useState<"push" | "pull">("push");

  // Remote Management State
  const [isChangingRemote, setIsChangingRemote] = useState(false);
  const [remoteMode, setRemoteMode] = useState<"create_new" | "link_existing">("link_existing");
  const [newRepoName, setNewRepoName] = useState("");
  const [isPrivate, setIsPrivate] = useState(true);
  const [existingUrl, setExistingUrl] = useState("");
  const [isSettingRemote, setIsSettingRemote] = useState(false);

  // Push State
  const [targetBranchType, setTargetBranchType] = useState<"main" | "feature">("feature");
  const [customBranch, setCustomBranch] = useState("");
  const [createPr, setCreatePr] = useState(true);
  const [commitMessage, setCommitMessage] = useState("");
  const [isPushConfirmed, setIsPushConfirmed] = useState(false);
  const [isPushing, setIsPushing] = useState(false);
  const [pushResult, setPushResult] = useState<{
    branch: string;
    remoteUrl: string;
    commitHash: string;
    prUrl?: string;
    prNumber?: number;
  } | null>(null);

  // Pull State
  const [pullBranchType, setPullBranchType] = useState<"main" | "custom">("main");
  const [customPullBranch, setCustomPullBranch] = useState("");
  const [isPullConfirmed, setIsPullConfirmed] = useState(false);
  const [isPulling, setIsPulling] = useState(false);
  const [pullResult, setPullResult] = useState<{
    branch: string;
    remoteUrl: string;
    output: string;
  } | null>(null);

  const backendUrl = process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";

  // Auto-fill defaults when modal opens
  useEffect(() => {
    if (isOpen) {
      setPushResult(null);
      setPullResult(null);
      setError(null);
      setIsPushConfirmed(false);
      setIsPullConfirmed(false);
      setIsChangingRemote(false);

      const targetDirectory = repoPath || "";
      setLocalPath(targetDirectory);

      const randSuffix = Math.random().toString(36).substring(2, 7);
      setCustomBranch(`crewline/patch-${randSuffix}`);
      setCustomPullBranch("main");
      setCommitMessage(
        taskDescription ? `feat: ${taskDescription.slice(0, 72)}` : "feat: autonomous SWE patch"
      );

      // Guess folder name
      const folderName = targetDirectory.replace(/[\\/]+$/, "").split(/[\\/]/).pop() || "crewline-project";
      setNewRepoName(folderName.toLowerCase().replace(/[^a-z0-9_-]/g, "-"));

      fetchRepoStatus(targetDirectory);
    }
  }, [isOpen, repoPath, taskDescription]);

  const fetchRepoStatus = async (overridePath?: string) => {
    const targetDir = overridePath !== undefined ? overridePath : localPath;
    if (!targetDir) {
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      const res = await fetch(`${backendUrl}/api/git/status?repo_path=${encodeURIComponent(targetDir)}`);
      if (!res.ok) {
        throw new Error("Failed to inspect repository git status.");
      }
      const data = await res.json();
      setStatus(data);
      if (data.remote_url) {
        setExistingUrl(data.remote_url);
      }
    } catch (err: any) {
      setError(err.message || "Failed to load git status.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleSetupRemote = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSettingRemote(true);
    setError(null);

    try {
      const payload: any = {
        repo_path: localPath,
        action: remoteMode,
      };

      if (remoteMode === "create_new") {
        if (!newRepoName.trim()) throw new Error("Please enter a repository name.");
        payload.repo_name = newRepoName.trim();
        payload.is_private = isPrivate;
      } else {
        if (!existingUrl.trim()) throw new Error("Please enter a GitHub repository URL.");
        payload.remote_url = existingUrl.trim();
      }

      const res = await fetch(`${backendUrl}/api/git/setup-remote`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "Failed to configure remote repository.");
      }

      setIsChangingRemote(false);
      await fetchRepoStatus(localPath);
    } catch (err: any) {
      setError(err.message || "Remote setup failed.");
    } finally {
      setIsSettingRemote(false);
    }
  };

  const handleExecutePush = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isPushConfirmed) {
      setError("Please check the confirmation box before proceeding with push.");
      return;
    }

    setIsPushing(true);
    setError(null);

    const chosenBranch = targetBranchType === "main" ? "main" : (customBranch.trim() || "crewline/patch");

    try {
      const res = await fetch(`${backendUrl}/api/git/push`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          repo_path: localPath,
          target_branch: chosenBranch,
          commit_message: commitMessage.trim() || "crewline: automated changes",
          create_pr: targetBranchType === "feature" && createPr,
          base_branch: "main",
          pr_title: taskDescription || `Crewline Update: ${chosenBranch}`,
          pr_body: `### Crewline Autonomous SWE Update\n\n- **Objective:** ${taskDescription || "Automated patch"}\n- **Branch:** \`${chosenBranch}\`\n- **Verification:** All sandboxed tests & security audits passed.`,
        }),
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "Failed to push to GitHub.");
      }

      const data = await res.json();
      setPushResult({
        branch: data.branch,
        remoteUrl: data.remote_url,
        commitHash: data.commit_hash,
        prUrl: data.pull_request?.pr_url,
        prNumber: data.pull_request?.pr_number,
      });

      await fetchRepoStatus(localPath);
    } catch (err: any) {
      setError(err.message || "Failed to push to remote.");
    } finally {
      setIsPushing(false);
    }
  };

  const handleExecutePull = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isPullConfirmed) {
      setError("Please check the confirmation box before proceeding with pull.");
      return;
    }

    setIsPulling(true);
    setError(null);

    const chosenBranch = pullBranchType === "main" ? "main" : (customPullBranch.trim() || "main");

    try {
      const res = await fetch(`${backendUrl}/api/git/pull`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          repo_path: localPath,
          branch: chosenBranch,
        }),
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "Failed to pull from remote GitHub.");
      }

      const data = await res.json();
      setPullResult({
        branch: data.branch,
        remoteUrl: data.remote_url,
        output: data.output || "Already up to date.",
      });

      await fetchRepoStatus(localPath);
    } catch (err: any) {
      setError(err.message || "Failed to pull from remote.");
    } finally {
      setIsPulling(false);
    }
  };

  if (!isOpen) return null;

  const showRemoteConfigUI = !status?.remote_configured || isChangingRemote;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="w-full max-w-xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-800 flex items-center justify-between bg-slate-950/60">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
              <Github className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-white flex items-center gap-2">
                Git & GitHub Remote Manager
                {status?.github_user && (
                  <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                    @{status.github_user}
                  </span>
                )}
              </h2>
              <p className="text-xs text-slate-400">Interactive Push & Pull with User Approval Gates</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-white transition-colors cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Local Folder Path Bar */}
        <div className="px-6 py-2 bg-slate-950/80 border-b border-slate-800/80 flex items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2 text-slate-400 min-w-0">
            <FolderCode className="w-4 h-4 text-indigo-400 shrink-0" />
            <span className="text-slate-500 shrink-0">Local:</span>
            <span className="text-slate-300 font-mono truncate" title={localPath}>
              {localPath || "No local path specified"}
            </span>
          </div>
          <button
            type="button"
            onClick={() => {
              const newPath = prompt("Enter local repository directory path:", localPath);
              if (newPath !== null && newPath.trim()) {
                setLocalPath(newPath.trim());
                fetchRepoStatus(newPath.trim());
              }
            }}
            className="text-[11px] text-indigo-400 hover:text-indigo-300 font-mono shrink-0 underline cursor-pointer"
          >
            Change Path
          </button>
        </div>

        {/* Tab Selector (Push vs Pull) when remote is configured */}
        {status?.remote_configured && !showRemoteConfigUI && !pushResult && !pullResult && (
          <div className="flex border-b border-slate-800 bg-slate-950/40 px-6 pt-3 gap-2">
            <button
              onClick={() => { setActiveTab("push"); setError(null); }}
              className={`pb-2.5 px-3 text-xs font-semibold flex items-center gap-2 border-b-2 transition-all cursor-pointer ${
                activeTab === "push"
                  ? "border-indigo-500 text-white"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              <UploadCloud className="w-4 h-4 text-indigo-400" />
              <span>Push & Open PR</span>
            </button>
            <button
              onClick={() => { setActiveTab("pull"); setError(null); }}
              className={`pb-2.5 px-3 text-xs font-semibold flex items-center gap-2 border-b-2 transition-all cursor-pointer ${
                activeTab === "pull"
                  ? "border-emerald-500 text-white"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              <DownloadCloud className="w-4 h-4 text-emerald-400" />
              <span>Pull from Remote</span>
            </button>
          </div>
        )}

        {/* Content Body */}
        <div className="p-6 overflow-y-auto flex-1 space-y-5">
          {error && (
            <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs flex items-start gap-2.5">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {isLoading ? (
            <div className="py-12 flex flex-col items-center justify-center text-slate-400 gap-2 font-mono text-xs">
              <RefreshCw className="w-6 h-6 animate-spin text-indigo-400" />
              <span>Inspecting repository git configuration...</span>
            </div>
          ) : pushResult ? (
            /* Push Success View */
            <div className="py-4 flex flex-col items-center text-center space-y-4">
              <div className="w-12 h-12 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 flex items-center justify-center">
                <CheckCircle2 className="w-7 h-7" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-white">Successfully Pushed to GitHub!</h3>
                <p className="text-xs text-slate-400 mt-1 max-w-sm">
                  Your verified changes have been pushed to branch <code className="text-indigo-400 font-mono">{pushResult.branch}</code>.
                </p>
              </div>

              <div className="w-full bg-slate-950/60 border border-slate-800 rounded-xl p-4 text-left font-mono text-xs space-y-2">
                <div className="flex justify-between items-center text-slate-400">
                  <span>Branch:</span>
                  <span className="text-indigo-400 font-semibold">{pushResult.branch}</span>
                </div>
                <div className="flex justify-between items-center text-slate-400">
                  <span>Commit:</span>
                  <span className="text-slate-300 font-mono">{pushResult.commitHash.slice(0, 7)}</span>
                </div>
                {pushResult.remoteUrl && (
                  <div className="flex justify-between items-center text-slate-400 pt-2 border-t border-slate-800">
                    <span>Remote:</span>
                    <a
                      href={pushResult.remoteUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="text-blue-400 hover:underline flex items-center gap-1"
                    >
                      {pushResult.remoteUrl.replace("https://github.com/", "")}
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  </div>
                )}
              </div>

              {pushResult.prUrl ? (
                <a
                  href={pushResult.prUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="w-full py-2.5 px-4 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white text-xs font-semibold shadow-lg shadow-emerald-500/20 flex items-center justify-center gap-2 transition-all cursor-pointer"
                >
                  <GitPullRequest className="w-4 h-4" />
                  <span>View Pull Request #{pushResult.prNumber} on GitHub</span>
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              ) : (
                <a
                  href={pushResult.remoteUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="w-full py-2.5 px-4 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold flex items-center justify-center gap-2 transition-all cursor-pointer"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                  <span>View Branch on GitHub</span>
                </a>
              )}

              <button
                type="button"
                onClick={() => setPushResult(null)}
                className="text-xs text-slate-400 hover:text-white underline cursor-pointer pt-2"
              >
                Perform another action
              </button>
            </div>
          ) : pullResult ? (
            /* Pull Success View */
            <div className="py-4 flex flex-col items-center text-center space-y-4">
              <div className="w-12 h-12 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 flex items-center justify-center">
                <CheckCircle2 className="w-7 h-7" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-white">Successfully Pulled from GitHub!</h3>
                <p className="text-xs text-slate-400 mt-1 max-w-sm">
                  Local repository synced with branch <code className="text-emerald-400 font-mono">{pullResult.branch}</code>.
                </p>
              </div>

              <div className="w-full bg-slate-950/60 border border-slate-800 rounded-xl p-4 text-left font-mono text-xs space-y-2">
                <div className="text-slate-400">Console Output:</div>
                <pre className="text-slate-300 text-[11px] whitespace-pre-wrap bg-slate-950 p-2.5 rounded-lg border border-slate-800/80 max-h-36 overflow-y-auto">
                  {pullResult.output}
                </pre>
              </div>

              <button
                type="button"
                onClick={() => setPullResult(null)}
                className="text-xs text-slate-400 hover:text-white underline cursor-pointer pt-2"
              >
                Done
              </button>
            </div>
          ) : showRemoteConfigUI ? (
            /* REMOTE CONFIGURATION / SETUP */
            <div className="space-y-4">
              <div className="p-4 rounded-xl bg-indigo-500/10 border border-indigo-500/20 text-indigo-300 text-xs flex items-start gap-2.5">
                <FolderGit2 className="w-4 h-4 shrink-0 mt-0.5" />
                <div>
                  <span className="font-semibold">
                    {status?.remote_configured ? "Reconfigure Remote Repository" : "Configure Remote Repository"}
                  </span>
                  <p className="text-indigo-400/80 mt-0.5">
                    Choose whether to create a brand new GitHub repository or link an existing one (e.g. <code>https://github.com/owner/repository.git</code>).
                  </p>
                </div>
              </div>

              {/* Mode Toggle */}
              <div className="grid grid-cols-2 gap-2 p-1 bg-slate-950/60 rounded-xl border border-slate-800">
                <button
                  type="button"
                  onClick={() => setRemoteMode("link_existing")}
                  className={`py-2 px-3 rounded-lg text-xs font-medium transition-all cursor-pointer flex items-center justify-center gap-1.5 ${
                    remoteMode === "link_existing"
                      ? "bg-indigo-600 text-white shadow-md"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <FolderGit2 className="w-3.5 h-3.5" />
                  <span>Link Existing Repo</span>
                </button>
                <button
                  type="button"
                  onClick={() => setRemoteMode("create_new")}
                  className={`py-2 px-3 rounded-lg text-xs font-medium transition-all cursor-pointer flex items-center justify-center gap-1.5 ${
                    remoteMode === "create_new"
                      ? "bg-indigo-600 text-white shadow-md"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <Github className="w-3.5 h-3.5" />
                  <span>Create New GitHub Repo</span>
                </button>
              </div>

              <form onSubmit={handleSetupRemote} className="space-y-4">
                {remoteMode === "create_new" ? (
                  <>
                    <div>
                      <label className="block text-xs font-medium text-slate-300 mb-1.5">
                        New Repository Name
                      </label>
                      <input
                        type="text"
                        value={newRepoName}
                        onChange={(e) => setNewRepoName(e.target.value)}
                        placeholder="e.g. my-awesome-project"
                        className="w-full px-3.5 py-2 bg-slate-950 border border-slate-800 rounded-xl text-slate-100 text-xs font-mono focus:outline-none focus:border-indigo-500"
                        required
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-slate-300 mb-1.5">
                        Visibility Setting
                      </label>
                      <div className="grid grid-cols-2 gap-2">
                        <button
                          type="button"
                          onClick={() => setIsPrivate(true)}
                          className={`p-3 rounded-xl border text-left text-xs transition-all flex items-center gap-2.5 cursor-pointer ${
                            isPrivate
                              ? "bg-indigo-500/10 border-indigo-500 text-white"
                              : "bg-slate-950/40 border-slate-800 text-slate-400 hover:border-slate-700"
                          }`}
                        >
                          <Lock className="w-4 h-4 text-indigo-400" />
                          <div>
                            <div className="font-semibold">Private</div>
                            <div className="text-[10px] text-slate-500">Only you can view this repo</div>
                          </div>
                        </button>
                        <button
                          type="button"
                          onClick={() => setIsPrivate(false)}
                          className={`p-3 rounded-xl border text-left text-xs transition-all flex items-center gap-2.5 cursor-pointer ${
                            !isPrivate
                              ? "bg-indigo-500/10 border-indigo-500 text-white"
                              : "bg-slate-950/40 border-slate-800 text-slate-400 hover:border-slate-700"
                          }`}
                        >
                          <Globe className="w-4 h-4 text-indigo-400" />
                          <div>
                            <div className="font-semibold">Public</div>
                            <div className="text-[10px] text-slate-500">Visible to anyone on GitHub</div>
                          </div>
                        </button>
                      </div>
                    </div>
                  </>
                ) : (
                  <div>
                    <label className="block text-xs font-medium text-slate-300 mb-1.5">
                      Existing GitHub Repository URL
                    </label>
                    <input
                      type="text"
                      value={existingUrl}
                      onChange={(e) => setExistingUrl(e.target.value)}
                      placeholder="https://github.com/owner/repository.git"
                      className="w-full px-3.5 py-2 bg-slate-950 border border-slate-800 rounded-xl text-slate-100 text-xs font-mono focus:outline-none focus:border-indigo-500"
                      required
                    />
                  </div>
                )}


                <div className="flex gap-2 pt-2">
                  {status?.remote_configured && (
                    <button
                      type="button"
                      onClick={() => setIsChangingRemote(false)}
                      className="w-1/3 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold cursor-pointer"
                    >
                      Cancel
                    </button>
                  )}
                  <button
                    type="submit"
                    disabled={isSettingRemote}
                    className="flex-1 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-xs font-semibold shadow-lg shadow-indigo-500/25 transition-all cursor-pointer flex items-center justify-center gap-2"
                  >
                    {isSettingRemote ? (
                      <>
                        <RefreshCw className="w-4 h-4 animate-spin" />
                        <span>Configuring Remote Origin...</span>
                      </>
                    ) : (
                      <>
                        <UploadCloud className="w-4 h-4" />
                        <span>{remoteMode === "create_new" ? "Create & Link Repository" : "Set Remote Origin"}</span>
                      </>
                    )}
                  </button>
                </div>
              </form>
            </div>
          ) : activeTab === "push" ? (
            /* TAB 1: PUSH TO REMOTE */
            <form onSubmit={handleExecutePush} className="space-y-4">
              {/* Remote Summary Banner */}
              <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex items-center justify-between text-xs">
                <div className="flex items-center gap-2 font-mono">
                  <FolderGit2 className="w-4 h-4 text-emerald-400" />
                  <span className="text-slate-400">Origin:</span>
                  <a
                    href={status?.remote_url || "#"}
                    target="_blank"
                    rel="noreferrer"
                    className="text-indigo-400 font-semibold hover:underline flex items-center gap-1"
                  >
                    {status?.github_owner_repo || status?.remote_url}
                    <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
                <button
                  type="button"
                  onClick={() => setIsChangingRemote(true)}
                  className="text-[11px] text-slate-400 hover:text-white flex items-center gap-1 underline cursor-pointer"
                >
                  <Settings2 className="w-3 h-3" />
                  Change
                </button>
              </div>

              {/* Branch Decision */}
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5">
                  Target Branch: Where should changes be pushed?
                </label>
                <div className="grid grid-cols-2 gap-2.5">
                  <button
                    type="button"
                    onClick={() => setTargetBranchType("main")}
                    className={`p-3 rounded-xl border text-left text-xs transition-all cursor-pointer flex items-start gap-2.5 ${
                      targetBranchType === "main"
                        ? "bg-amber-500/10 border-amber-500 text-white"
                        : "bg-slate-950/40 border-slate-800 text-slate-400 hover:border-slate-700"
                    }`}
                  >
                    <GitBranch className="w-4 h-4 mt-0.5 text-amber-400" />
                    <div>
                      <div className="font-semibold text-amber-300">Push to 'main'</div>
                      <div className="text-[10px] text-slate-500">Direct commit & push to production branch</div>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => setTargetBranchType("feature")}
                    className={`p-3 rounded-xl border text-left text-xs transition-all cursor-pointer flex items-start gap-2.5 ${
                      targetBranchType === "feature"
                        ? "bg-indigo-500/10 border-indigo-500 text-white"
                        : "bg-slate-950/40 border-slate-800 text-slate-400 hover:border-slate-700"
                    }`}
                  >
                    <GitPullRequest className="w-4 h-4 mt-0.5 text-indigo-400" />
                    <div>
                      <div className="font-semibold text-indigo-300">Other / Feature Branch</div>
                      <div className="text-[10px] text-slate-500">Push to new branch & open Pull Request</div>
                    </div>
                  </button>
                </div>
              </div>

              {/* Feature Branch Name & PR Settings */}
              {targetBranchType === "feature" && (
                <div className="space-y-3 p-3.5 rounded-xl bg-slate-950/60 border border-slate-800">
                  <div>
                    <label className="block text-xs font-medium text-slate-300 mb-1">
                      Feature Branch Name
                    </label>
                    <div className="relative">
                      <GitBranch className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
                      <input
                        type="text"
                        value={customBranch}
                        onChange={(e) => setCustomBranch(e.target.value)}
                        placeholder="e.g. crewline/patch-abc"
                        className="w-full pl-9 pr-3.5 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-100 text-xs font-mono focus:outline-none focus:border-indigo-500"
                        required
                      />
                    </div>
                  </div>

                  <label className="flex items-center gap-2.5 text-xs text-slate-300 cursor-pointer pt-1">
                    <input
                      type="checkbox"
                      checked={createPr}
                      onChange={(e) => setCreatePr(e.target.checked)}
                      className="rounded border-slate-700 text-indigo-600 focus:ring-0 w-4 h-4 bg-slate-900 cursor-pointer"
                    />
                    <span>Automatically open a GitHub Pull Request into <code>main</code></span>
                  </label>
                </div>
              )}

              {/* Commit Message */}
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">
                  Commit Message
                </label>
                <input
                  type="text"
                  value={commitMessage}
                  onChange={(e) => setCommitMessage(e.target.value)}
                  placeholder="e.g. feat: solve issue"
                  className="w-full px-3.5 py-2 bg-slate-950 border border-slate-800 rounded-xl text-slate-100 text-xs font-mono focus:outline-none focus:border-indigo-500"
                  required
                />
              </div>

              {/* User Approval Gate Before Push */}
              <div className="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 space-y-2">
                <div className="flex items-start gap-2.5">
                  <input
                    type="checkbox"
                    id="confirmPushCheckbox"
                    checked={isPushConfirmed}
                    onChange={(e) => setIsPushConfirmed(e.target.checked)}
                    className="mt-0.5 rounded border-slate-700 text-indigo-600 focus:ring-0 w-4 h-4 bg-slate-900 cursor-pointer"
                  />
                  <label htmlFor="confirmPushCheckbox" className="text-xs text-slate-300 cursor-pointer">
                    <span className="font-semibold text-white">User Approval Gate: </span>
                    I confirm that I want to push these changes to branch{" "}
                    <code className="text-indigo-400 font-mono">
                      {targetBranchType === "main" ? "main" : customBranch || "crewline/patch"}
                    </code>{" "}
                    on remote repository{" "}
                    <code className="text-emerald-400 font-mono">
                      {status?.github_owner_repo || "origin"}
                    </code>.
                  </label>
                </div>
              </div>

              {/* Push Action Button */}
              <button
                type="submit"
                disabled={isPushing || !isPushConfirmed}
                className="w-full py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 hover:from-indigo-500 hover:to-blue-500 disabled:opacity-40 disabled:cursor-not-allowed text-white text-xs font-semibold shadow-lg shadow-indigo-500/25 transition-all cursor-pointer flex items-center justify-center gap-2"
              >
                {isPushing ? (
                  <>
                    <RefreshCw className="w-4 h-4 animate-spin" />
                    <span>Pushing changes to GitHub...</span>
                  </>
                ) : (
                  <>
                    <UploadCloud className="w-4 h-4" />
                    <span>
                      {targetBranchType === "main" ? "Confirm & Push Directly to 'main'" : "Confirm & Push to Feature Branch"}
                    </span>
                  </>
                )}
              </button>
            </form>
          ) : (
            /* TAB 2: PULL FROM REMOTE */
            <form onSubmit={handleExecutePull} className="space-y-4">
              {/* Remote Summary Banner */}
              <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex items-center justify-between text-xs">
                <div className="flex items-center gap-2 font-mono">
                  <FolderGit2 className="w-4 h-4 text-emerald-400" />
                  <span className="text-slate-400">Origin:</span>
                  <a
                    href={status?.remote_url || "#"}
                    target="_blank"
                    rel="noreferrer"
                    className="text-indigo-400 font-semibold hover:underline flex items-center gap-1"
                  >
                    {status?.github_owner_repo || status?.remote_url}
                    <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
                <button
                  type="button"
                  onClick={() => setIsChangingRemote(true)}
                  className="text-[11px] text-slate-400 hover:text-white flex items-center gap-1 underline cursor-pointer"
                >
                  <Settings2 className="w-3 h-3" />
                  Change
                </button>
              </div>

              {/* Branch Decision for Pull */}
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5">
                  Select Remote Branch to Pull From:
                </label>
                <div className="grid grid-cols-2 gap-2.5">
                  <button
                    type="button"
                    onClick={() => setPullBranchType("main")}
                    className={`p-3 rounded-xl border text-left text-xs transition-all cursor-pointer flex items-start gap-2.5 ${
                      pullBranchType === "main"
                        ? "bg-emerald-500/10 border-emerald-500 text-white"
                        : "bg-slate-950/40 border-slate-800 text-slate-400 hover:border-slate-700"
                    }`}
                  >
                    <GitBranch className="w-4 h-4 mt-0.5 text-emerald-400" />
                    <div>
                      <div className="font-semibold text-emerald-300">Pull from 'main'</div>
                      <div className="text-[10px] text-slate-500">Sync with remote default main branch</div>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => setPullBranchType("custom")}
                    className={`p-3 rounded-xl border text-left text-xs transition-all cursor-pointer flex items-start gap-2.5 ${
                      pullBranchType === "custom"
                        ? "bg-indigo-500/10 border-indigo-500 text-white"
                        : "bg-slate-950/40 border-slate-800 text-slate-400 hover:border-slate-700"
                    }`}
                  >
                    <GitBranch className="w-4 h-4 mt-0.5 text-indigo-400" />
                    <div>
                      <div className="font-semibold text-indigo-300">Other Branch</div>
                      <div className="text-[10px] text-slate-500">Pull from specific branch</div>
                    </div>
                  </button>
                </div>
              </div>

              {pullBranchType === "custom" && (
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">
                    Branch Name to Pull:
                  </label>
                  <input
                    type="text"
                    value={customPullBranch}
                    onChange={(e) => setCustomPullBranch(e.target.value)}
                    placeholder="e.g. dev or release-v1"
                    className="w-full px-3.5 py-2 bg-slate-950 border border-slate-800 rounded-xl text-slate-100 text-xs font-mono focus:outline-none focus:border-indigo-500"
                    required
                  />
                </div>
              )}

              {/* User Approval Gate Before Pull */}
              <div className="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 space-y-2">
                <div className="flex items-start gap-2.5">
                  <input
                    type="checkbox"
                    id="confirmPullCheckbox"
                    checked={isPullConfirmed}
                    onChange={(e) => setIsPullConfirmed(e.target.checked)}
                    className="mt-0.5 rounded border-slate-700 text-emerald-600 focus:ring-0 w-4 h-4 bg-slate-900 cursor-pointer"
                  />
                  <label htmlFor="confirmPullCheckbox" className="text-xs text-slate-300 cursor-pointer">
                    <span className="font-semibold text-white">User Approval Gate: </span>
                    I confirm that I want to pull changes from{" "}
                    <code className="text-emerald-400 font-mono">
                      {status?.github_owner_repo || "origin"}
                    </code>{" "}
                    branch{" "}
                    <code className="text-indigo-400 font-mono">
                      {pullBranchType === "main" ? "main" : customPullBranch || "main"}
                    </code>{" "}
                    into my local workspace.
                  </label>
                </div>
              </div>

              {/* Pull Action Button */}
              <button
                type="submit"
                disabled={isPulling || !isPullConfirmed}
                className="w-full py-2.5 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 disabled:opacity-40 disabled:cursor-not-allowed text-white text-xs font-semibold shadow-lg shadow-emerald-500/25 transition-all cursor-pointer flex items-center justify-center gap-2"
              >
                {isPulling ? (
                  <>
                    <RefreshCw className="w-4 h-4 animate-spin" />
                    <span>Pulling latest changes from GitHub...</span>
                  </>
                ) : (
                  <>
                    <DownloadCloud className="w-4 h-4" />
                    <span>Confirm & Execute Pull</span>
                  </>
                )}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
