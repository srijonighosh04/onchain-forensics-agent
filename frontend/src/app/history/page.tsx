"use client";

import React, { useState, useEffect } from "react";
import { useRouter } from "next/navigation";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface HistoryItem {
  id: string;
  seed_address: string;
  status: string;
  risk_score: number | null;
  created_at: string;
  report_json?: {
    wallets_count?: number;
    flagged_patterns_count?: number;
    error?: string;
    error_type?: string;
  } | null;
}

export default function InvestigationHistory() {
  const router = useRouter();
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copiedAddress, setCopiedAddress] = useState<string | null>(null);
  const [backendStatus, setBackendStatus] = useState<"checking" | "online" | "waking" | "offline">("checking");

  useEffect(() => {
    let isMounted = true;
    const checkHealth = async () => {
      const controller = new AbortController();
      const id = setTimeout(() => controller.abort(), 6000);
      try {
        const res = await fetch(`${API_BASE_URL}/health`, { signal: controller.signal });
        clearTimeout(id);
        if (res.ok) {
          if (isMounted) setBackendStatus("online");
        } else {
          if (isMounted) setBackendStatus("offline");
        }
      } catch (err: any) {
        clearTimeout(id);
        if (isMounted) {
          if (err.name === "AbortError") {
            setBackendStatus("waking");
          } else {
            setBackendStatus("offline");
          }
        }
      }
    };
    checkHealth();
    const interval = setInterval(checkHealth, 15000);
    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, []);

  useEffect(() => {
    let isMounted = true;
    const fetchHistory = async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/investigations`);
        if (!res.ok) throw new Error("Failed to load investigation history list.");
        const data = await res.json();
        if (isMounted) {
          setHistory(data);
        }
      } catch (err: any) {
        console.error(err);
        if (isMounted) setError(err.message || "Failed to retrieve history logs.");
      } finally {
        if (isMounted) setLoading(false);
      }
    };
    fetchHistory();
    return () => {
      isMounted = false;
    };
  }, []);

  const handleCopy = (addr: string, e: React.MouseEvent) => {
    e.stopPropagation(); // prevent card click redirect
    navigator.clipboard.writeText(addr);
    setCopiedAddress(addr);
    setTimeout(() => setCopiedAddress(null), 2000);
  };

  const getRiskColor = (score: number | null): string => {
    if (score === null) return "text-neutral-400 border-neutral-800 bg-neutral-900";
    if (score >= 70) return "text-red-400 border-red-900/50 bg-red-950/20";
    if (score >= 30) return "text-amber-400 border-amber-900/50 bg-amber-950/20";
    return "text-emerald-400 border-emerald-900/50 bg-emerald-950/20";
  };

  const getStatusStyle = (status: string): string => {
    switch (status.toLowerCase()) {
      case "complete":
        return "text-emerald-400 border-emerald-900/50 bg-emerald-950/25";
      case "failed":
        return "text-red-400 border-red-900/50 bg-red-950/25";
      case "running":
        return "text-amber-400 border-amber-900/50 bg-amber-950/25 animate-pulse";
      default:
        return "text-neutral-400 border-neutral-800 bg-neutral-900/40";
    }
  };

  const formatTimestamp = (ts: string): string => {
    if (!ts) return "N/A";
    try {
      const date = new Date(ts);
      if (isNaN(date.getTime())) return ts;
      return date.toLocaleDateString(undefined, {
        dateStyle: "short"
      }) + " " + date.toLocaleTimeString(undefined, {
        timeStyle: "short"
      });
    } catch {
      return ts;
    }
  };

  return (
    <div className="min-h-screen bg-neutral-950 text-neutral-100 font-mono flex flex-col justify-between selection:bg-emerald-500 selection:text-neutral-950">
      
      {/* Header */}
      <header className="border-b border-neutral-800 bg-neutral-950 px-6 h-16 flex items-center justify-between sticky top-0 z-50">
        <div className="flex items-center gap-3">
          <button onClick={() => router.push("/")} className="w-6 h-6 rounded bg-emerald-500 flex items-center justify-center font-bold text-neutral-950 text-sm">
            ØF
          </button>
          <div className="flex flex-col">
            <span className="font-semibold tracking-tight text-neutral-200 text-xs">
              ON-CHAIN FORENSICS CORE
            </span>
            <span className="text-[10px] text-neutral-500">
              HISTORY DIRECTORY
            </span>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={() => router.push("/")}
            className="text-xs text-emerald-400 hover:text-emerald-300 border border-emerald-900/40 bg-emerald-950/5 px-3 py-1.5 rounded transition-all mr-2"
          >
            NEW_INVESTIGATION
          </button>
          
          <div className="flex items-center gap-2 text-xs font-mono select-none hidden sm:flex">
            {backendStatus === "checking" && (
              <span className="text-neutral-500 flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-neutral-600 animate-pulse" />
                API: CHECKING
              </span>
            )}
            {backendStatus === "online" && (
              <span className="text-emerald-400 flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                API: ONLINE
              </span>
            )}
            {backendStatus === "waking" && (
              <span className="text-amber-400 flex items-center gap-1.5 animate-pulse">
                <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
                API: WAKING_UP (~50s)
              </span>
            )}
            {backendStatus === "offline" && (
              <span className="text-red-400 flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-red-500 animate-ping" />
                API: OFFLINE
              </span>
            )}
          </div>
        </div>
      </header>

      {/* Main Container */}
      <main className="max-w-5xl w-full mx-auto px-6 py-12 flex-1 space-y-8">
        
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-neutral-850 pb-6">
          <div className="space-y-1.5">
            <h1 className="text-xl font-bold tracking-tight text-neutral-200">
              VII. HISTORICAL_TRACE_LOGS
            </h1>
            <p className="text-xs text-neutral-500 font-sans max-w-lg leading-relaxed">
              List of all past forensic investigations crawled on the network. Select any address profile to restore the reasoning graph and audit details.
            </p>
          </div>
        </div>

        {/* Loading Skeleton */}
        {loading && (
          <div className="space-y-4">
            {[1, 2, 3, 4, 5].map((idx) => (
              <div key={idx} className="animate-pulse border border-neutral-850 bg-neutral-900/10 rounded p-5 flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
                <div className="space-y-2 flex-1">
                  <div className="h-4 bg-neutral-900 rounded w-1/3" />
                  <div className="h-3 bg-neutral-900 rounded w-1/2" />
                </div>
                <div className="flex items-center gap-4">
                  <div className="h-8 bg-neutral-900 rounded w-20" />
                  <div className="h-8 bg-neutral-900 rounded w-28" />
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Error Alert */}
        {!loading && error && (
          <div className="bg-red-500/10 border border-red-500/20 text-red-400 text-xs p-4 rounded flex items-start gap-2.5">
            <span className="font-bold">ERROR:</span>
            <span className="font-sans leading-relaxed">{error}</span>
          </div>
        )}

        {/* Empty State */}
        {!loading && !error && history.length === 0 && (
          <div className="border border-dashed border-neutral-800 rounded-lg p-16 text-center space-y-4">
            <span className="text-3xl block">📂</span>
            <div className="text-xs text-neutral-400 uppercase tracking-widest font-mono">No past investigations indexed.</div>
            <button
              onClick={() => router.push("/")}
              className="bg-emerald-500 text-neutral-950 font-bold text-xs px-5 py-2.5 rounded hover:bg-emerald-400 transition-all uppercase tracking-wider"
            >
              Start First Investigation
            </button>
          </div>
        )}

        {/* History Card List */}
        {!loading && !error && history.length > 0 && (
          <div className="space-y-4">
            {history.map((item) => {
              const riskColors = getRiskColor(item.risk_score);
              const statusStyle = getStatusStyle(item.status);
              const truncatedAddr = `${item.seed_address.slice(0, 8)}...${item.seed_address.slice(-6)}`;
              
              return (
                <div
                  key={item.id}
                  onClick={() => router.push(`/investigations/${item.id}`)}
                  className="border border-neutral-850 hover:border-neutral-700 bg-neutral-900/20 hover:bg-neutral-900/40 rounded p-5 flex flex-col md:flex-row justify-between items-start md:items-center gap-4 cursor-pointer transition-all shadow-sm"
                >
                  <div className="space-y-2 flex-1">
                    <div className="flex flex-wrap items-center gap-3">
                      <span className="text-sm font-bold text-neutral-200 font-mono">
                        {truncatedAddr}
                      </span>
                      <button
                        onClick={(e) => handleCopy(item.seed_address, e)}
                        className="text-[9px] text-neutral-500 hover:text-neutral-300 bg-neutral-950 px-1.5 py-0.5 rounded border border-neutral-850"
                      >
                        {copiedAddress === item.seed_address ? "COPIED" : "COPY"}
                      </button>
                    </div>

                    <div className="flex flex-wrap gap-x-4 gap-y-1 text-[10px] text-neutral-500 font-mono">
                      <span>CRAWLED_AT: {formatTimestamp(item.created_at)}</span>
                      {item.report_json?.wallets_count !== undefined && (
                        <span>WALLETS: {item.report_json.wallets_count}</span>
                      )}
                      {item.report_json?.flagged_patterns_count !== undefined && (
                        <span>PATTERNS: {item.report_json.flagged_patterns_count}</span>
                      )}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-3 w-full md:w-auto justify-end">
                    <div className={`px-2.5 py-1 border rounded text-xs font-bold font-mono tracking-wide ${statusStyle}`}>
                      {item.status.toUpperCase()}
                    </div>
                    
                    <div className={`px-3 py-1 border rounded text-xs font-bold font-mono min-w-[85px] text-center ${riskColors}`}>
                      {item.risk_score !== null ? `RISK: ${item.risk_score}%` : "RISK: N/A"}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}

      </main>

      {/* Footer */}
      <footer className="border-t border-neutral-900 py-6 bg-neutral-950/50 text-center text-xs text-neutral-600 tracking-wider">
        CORE_FORENSICS_SYSTEM_LOCAL_SESSION | VER: 1.0.0
      </footer>
    </div>
  );
}
