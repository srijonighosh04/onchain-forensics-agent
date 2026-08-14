"use client";

import React, { useState, useEffect } from "react";
import { useRouter } from "next/navigation";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface DemoWallet {
  label: string;
  address: string;
  description: string;
}

const DEMO_WALLETS: DemoWallet[] = [
  {
    label: "Tornado Cash Pool (10 ETH)",
    address: "0x910cbd523d97204a534783f0a404c2e687887559",
    description: "Sanctioned mixer contract with deep flow paths."
  },
  {
    label: "Binance Hot Wallet 1",
    address: "0x28C6c06298d514Db089934071355E5743bf21d60",
    description: "High-volume exchange wallet for validating flow exits."
  },
  {
    label: "Lazarus Ronin Hack Address",
    address: "0x2705b7b752932115f532a67e789d31b0c0347318",
    description: "Sanctioned validator exploit address from Phase 2 seed."
  }
];

export default function Home() {
  const router = useRouter();
  const [address, setAddress] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [backendStatus, setBackendStatus] = useState<"checking" | "online" | "waking" | "offline">("checking");

  useEffect(() => {
    let isMounted = true;
    const checkHealth = async () => {
      const controller = new AbortController();
      const id = setTimeout(() => controller.abort(), 6000); // 6s timeout to capture Render sleep state
      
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
    
    // Periodically poll health every 15s to auto-clear waking/offline status once resolved
    const interval = setInterval(checkHealth, 15000);
    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, []);

  const validateAddress = (addr: string): boolean => {
    return /^0x[a-fA-F0-9]{40}$/.test(addr);
  };

  const handleInvestigate = async (targetAddress: string) => {
    setErrorMsg(null);
    const cleanAddr = targetAddress.trim();

    if (!cleanAddr) {
      setErrorMsg("Please enter a wallet address.");
      return;
    }

    if (!validateAddress(cleanAddr)) {
      setErrorMsg("Invalid EVM address format. Must start with '0x' and be exactly 42 characters.");
      return;
    }

    setIsSubmitting(true);
    try {
      const response = await fetch(`${API_BASE_URL}/api/investigations`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          address: cleanAddr,
          depth: 2,
          max_nodes: 200
        })
      });

      if (!response.ok) {
        let detail = "Investigation creation failed.";
        try {
          const errData = await response.json();
          detail = errData.detail || detail;
        } catch {
          // ignore
        }

        if (response.status === 429) {
          throw new Error("Rate limit reached on Etherscan nodes. Please retry in a few seconds.");
        } else if (response.status === 502) {
          throw new Error("Etherscan API upstream failure. Unable to pull transaction history.");
        } else {
          throw new Error(detail);
        }
      }

      const data = await response.json();
      const uuid = data.investigation_id;
      
      // Redirect to detail dashboard page
      router.push(`/investigations/${uuid}`);
    } catch (err: any) {
      console.error(err);
      setErrorMsg(err.message || "An unexpected connection error occurred.");
      setIsSubmitting(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    handleInvestigate(address);
  };

  return (
    <div className="min-h-screen bg-neutral-950 text-neutral-100 font-mono flex flex-col justify-between selection:bg-emerald-500 selection:text-neutral-950 overflow-x-hidden relative">
      
      {/* Visual background aesthetics */}
      <div className="absolute inset-0 bg-[linear-gradient(to_right,#1f29370a_1px,transparent_1px),linear-gradient(to_bottom,#1f29370a_1px,transparent_1px)] bg-[size:4rem_4rem] pointer-events-none" />
      <div className="absolute top-1/4 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] bg-emerald-500/5 rounded-full blur-[140px] pointer-events-none" />
      
      {/* Header */}
      <header className="border-b border-neutral-800/80 bg-neutral-950/80 backdrop-blur-md sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-6 h-6 rounded bg-emerald-500 flex items-center justify-center font-bold text-neutral-950 text-sm">
              ØF
            </div>
            <span className="font-semibold tracking-tight text-neutral-200">
              ON-CHAIN FORENSICS CORE
            </span>
          </div>
          <div className="flex items-center gap-4">
            <button
              onClick={() => router.push("/history")}
              className="text-xs text-neutral-400 hover:text-neutral-200 border border-neutral-850 bg-neutral-900/50 px-3 py-1.5 rounded transition-all"
            >
              VIEW_HISTORY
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
        </div>
      </header>

      {/* Main Console Workspace */}
      <main className="max-w-4xl w-full mx-auto px-6 py-16 flex-1 flex flex-col justify-center">
        
        {/* Terminal Header */}
        <div className="space-y-4 mb-10 text-center">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded border border-emerald-500/20 bg-emerald-500/5 text-emerald-400 text-xs tracking-wider uppercase">
            🛡️ FORENSIC RECONNAISSANCE CLIENT v1.0.0
          </div>
          <h1 className="text-3xl md:text-5xl font-bold tracking-tight text-neutral-50">
            AUTONOMOUS AML FORENSICS
          </h1>
          <p className="text-sm text-neutral-400 max-w-xl mx-auto font-sans leading-relaxed">
            Enter an EVM wallet address to execute BFS network crawl, match suspicious patterns, index AML risk, and spawn report summarization agents.
          </p>
        </div>

        {/* Console Box */}
        <div className="bg-neutral-900/60 border border-neutral-800/80 rounded p-6 backdrop-blur-xl shadow-2xl relative">
          <div className="absolute top-0 inset-x-0 h-[1px] bg-gradient-to-r from-transparent via-neutral-700 to-transparent" />
          
          {backendStatus === "waking" && (
            <div className="mb-6 bg-amber-950/20 border border-amber-900/40 text-amber-400 text-xs p-4 rounded flex items-start gap-2.5 leading-relaxed font-sans animate-pulse">
              <span className="text-base">⚠️</span>
              <div>
                <span className="font-bold font-mono uppercase block mb-0.5">Forensic API Server Spinning Up:</span>
                The backend service is sleeping on the free hosting tier and is currently booting. This initial start can take up to 50 seconds. You may proceed; requests will complete once active.
              </div>
            </div>
          )}

          {backendStatus === "offline" && (
            <div className="mb-6 bg-red-500/10 border border-red-500/20 text-red-400 text-xs p-4 rounded flex items-start gap-2.5 leading-relaxed font-sans">
              <span className="text-base">❌</span>
              <div>
                <span className="font-bold font-mono uppercase block mb-0.5">Forensic API Server Offline:</span>
                Unable to establish a connection with the compliance API. Please check your network or ensure the backend service is running at <code className="font-mono text-neutral-200 bg-neutral-900 px-1 py-0.5 rounded text-[10px] break-all">{API_BASE_URL}</code>.
              </div>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-6">
            <div className="space-y-2">
              <label htmlFor="address-input" className="block text-xs text-neutral-400 uppercase tracking-widest">
                TARGET_SEED_WALLET_ADDRESS:
              </label>
              
              <div className="flex flex-col md:flex-row gap-3">
                <input
                  id="address-input"
                  type="text"
                  placeholder="Enter EVM Address (0x...) or select demo below..."
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  disabled={isSubmitting}
                  className="flex-1 bg-neutral-950 border border-neutral-800 focus:border-emerald-500/50 rounded py-3.5 px-4 text-sm text-neutral-200 placeholder-neutral-700 outline-none transition-all focus:ring-1 focus:ring-emerald-500/20"
                />
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="bg-emerald-500 text-neutral-950 hover:bg-emerald-400 disabled:bg-neutral-800 disabled:text-neutral-600 font-bold text-xs px-6 py-4 rounded transition-all tracking-wider uppercase"
                >
                  {isSubmitting ? "PROCESSING..." : "RUN_TRACE"}
                </button>
              </div>
            </div>

            {/* Error alerts */}
            {errorMsg && (
              <div className="bg-red-500/10 border border-red-500/20 text-red-400 text-xs p-4 rounded flex items-start gap-2.5">
                <span className="font-bold">ALERT:</span>
                <span className="font-sans leading-relaxed">{errorMsg}</span>
              </div>
            )}
          </form>

          {/* Seed Wallet Selectors */}
          <div className="mt-8 border-t border-neutral-800/60 pt-6">
            <span className="text-xs text-neutral-500 uppercase tracking-widest block mb-4">
              PRELOADED_SEEDED_PROFILES:
            </span>
            
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {DEMO_WALLETS.map((demo) => (
                <button
                  key={demo.label}
                  type="button"
                  onClick={() => {
                    setAddress(demo.address);
                    handleInvestigate(demo.address);
                  }}
                  disabled={isSubmitting}
                  className="text-left p-4 bg-neutral-950 border border-neutral-850 hover:border-neutral-700 rounded transition-all group hover:bg-neutral-950/80"
                >
                  <span className="text-xs font-bold text-neutral-300 group-hover:text-emerald-400 transition-colors block mb-1">
                    {demo.label}
                  </span>
                  <span className="text-[10px] text-neutral-600 break-all block mb-2">
                    {demo.address}
                  </span>
                  <span className="text-[10px] text-neutral-400 font-sans block leading-normal">
                    {demo.description}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Dashboard Specifications */}
        <div className="mt-8 grid grid-cols-1 md:grid-cols-3 gap-4 text-center">
          <div className="p-4 border border-neutral-900 bg-neutral-900/10 rounded">
            <span className="text-xs text-neutral-500 uppercase block mb-1">BFS_DEPTH_LIMIT</span>
            <span className="text-sm font-bold text-neutral-300">2 HOPS</span>
          </div>
          <div className="p-4 border border-neutral-900 bg-neutral-900/10 rounded">
            <span className="text-xs text-neutral-500 uppercase block mb-1">MAX_EXPANSION_NODES</span>
            <span className="text-sm font-bold text-neutral-300">200 UNIQUE</span>
          </div>
          <div className="p-4 border border-neutral-900 bg-neutral-900/10 rounded">
            <span className="text-xs text-neutral-500 uppercase block mb-1">HEURISTIC_DETECTORS</span>
            <span className="text-sm font-bold text-neutral-300">5 PATTERNS</span>
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="border-t border-neutral-900 py-6 bg-neutral-950/50 text-center text-xs text-neutral-600 tracking-wider">
        CORE_FORENSICS_SYSTEM_LOCAL_SESSION | VER: 1.0.0
      </footer>
    </div>
  );
}
