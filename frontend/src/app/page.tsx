"use client";

import React, { useState, useEffect } from "react";

export default function Home() {
  const [searchQuery, setSearchQuery] = useState("");
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analysisStep, setAnalysisStep] = useState(0);
  const [showResults, setShowResults] = useState(false);
  const [backendStatus, setBackendStatus] = useState<"loading" | "online" | "offline">("loading");

  // Fetch health check endpoint on load to verify connectivity
  useEffect(() => {
    fetch("http://localhost:8000/health")
      .then((res) => {
        if (res.ok) {
          setBackendStatus("online");
        } else {
          setBackendStatus("offline");
        }
      })
      .catch(() => {
        setBackendStatus("offline");
      });
  }, []);

  const demoAddresses = [
    { label: "Tornado Cash User", address: "0x777777c9898D384F785Ee44Acfe945efDFf5f3E8" },
    { label: "Exchange Hot Wallet", address: "0x3f5CE5FBFe3E9af3971dD833D26bA9b5C936f0bE" },
    { label: "Suspicious Swapper", address: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48" }
  ];

  const simulationSteps = [
    "Initializing Forensic Agent...",
    "Querying Etherscan API for address transaction history...",
    "Building address adjacency matrix (depth: 2)...",
    "Running heuristics for illicit mixers & known hops...",
    "Evaluating risk metrics & wallet profile classification...",
    "Finalizing tracing dashboard..."
  ];

  useEffect(() => {
    if (!isAnalyzing) return;
    
    setAnalysisStep(0);
    setShowResults(false);

    const interval = setInterval(() => {
      setAnalysisStep((prev) => {
        if (prev < simulationSteps.length - 1) {
          return prev + 1;
        } else {
          clearInterval(interval);
          setIsAnalyzing(false);
          setShowResults(true);
          return prev;
        }
      });
    }, 800);

    return () => clearInterval(interval);
  }, [isAnalyzing]);

  const handleAnalyze = (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setIsAnalyzing(true);
  };

  return (
    <div className="min-h-screen bg-neutral-950 text-neutral-100 font-sans selection:bg-emerald-500 selection:text-neutral-950 overflow-x-hidden relative">
      
      {/* Abstract background glow grids */}
      <div className="absolute inset-0 bg-[linear-gradient(to_right,#1f293710_1px,transparent_1px),linear-gradient(to_bottom,#1f293710_1px,transparent_1px)] bg-[size:4rem_4rem] pointer-events-none" />
      <div className="absolute top-1/4 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[500px] h-[500px] bg-emerald-500/10 rounded-full blur-[120px] pointer-events-none" />
      <div className="absolute bottom-10 left-10 w-[300px] h-[300px] bg-blue-500/10 rounded-full blur-[100px] pointer-events-none" />

      {/* Header / Navbar */}
      <header className="border-b border-neutral-800/80 bg-neutral-950/70 backdrop-blur-md sticky top-0 z-50 transition-all duration-300">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-emerald-500 to-teal-400 flex items-center justify-center font-bold text-neutral-950 tracking-wider shadow-[0_0_15px_rgba(16,185,129,0.3)]">
              ØF
            </div>
            <span className="font-semibold tracking-tight text-lg bg-gradient-to-r from-neutral-50 via-neutral-100 to-neutral-400 bg-clip-text text-transparent">
              On-Chain Forensics Agent
            </span>
          </div>

          <div className="flex items-center gap-4 text-sm">
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-neutral-900 border border-neutral-800">
              <span className="relative flex h-2 w-2">
                <span className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${backendStatus === "online" ? "bg-emerald-400" : backendStatus === "loading" ? "bg-amber-400" : "bg-red-400"}`}></span>
                <span className={`relative inline-flex rounded-full h-2 w-2 ${backendStatus === "online" ? "bg-emerald-500" : backendStatus === "loading" ? "bg-amber-500" : "bg-red-500"}`}></span>
              </span>
              <span className="text-xs text-neutral-400 font-medium font-mono">
                API: {backendStatus === "online" ? "ONLINE" : backendStatus === "loading" ? "CONNECTING" : "OFFLINE"}
              </span>
            </div>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <main className="max-w-6xl mx-auto px-6 py-20 relative z-10 flex flex-col items-center">
        <div className="text-center space-y-6 max-w-3xl mb-12">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border border-emerald-500/20 bg-emerald-500/5 text-emerald-400 text-xs font-mono tracking-wide uppercase">
            🛡️ AI-Powered AML Detection Scaffolding
          </div>
          <h1 className="text-4xl md:text-6xl font-extrabold tracking-tight leading-none bg-gradient-to-b from-neutral-50 via-neutral-100 to-neutral-500 bg-clip-text text-transparent">
            On-Chain Forensics Agent
          </h1>
          <p className="text-lg text-neutral-400 font-light leading-relaxed max-w-2xl mx-auto">
            An autonomous agent that traces blockchain wallet activity to detect money-laundering patterns and generate high-fidelity flow diagnostics.
          </p>
        </div>

        {/* Console & Search Workspace */}
        <div className="w-full max-w-4xl bg-neutral-900/60 border border-neutral-800/80 rounded-2xl p-6 md:p-8 backdrop-blur-xl shadow-2xl relative overflow-hidden group">
          <div className="absolute top-0 inset-x-0 h-[1px] bg-gradient-to-r from-transparent via-neutral-700 to-transparent" />
          
          <form onSubmit={handleAnalyze} className="space-y-6">
            <div>
              <label htmlFor="address-input" className="block text-xs font-mono text-neutral-400 mb-2 uppercase tracking-widest">
                Search Wallet Address or Transaction Hash
              </label>
              <div className="relative rounded-xl overflow-hidden shadow-inner group">
                <input
                  id="address-input"
                  type="text"
                  placeholder="Enter EVM Address (0x...) or Tx Hash..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  disabled={isAnalyzing}
                  className="w-full bg-neutral-950/80 border border-neutral-800 focus:border-emerald-500/50 rounded-xl py-4 pl-12 pr-32 text-sm text-neutral-200 placeholder-neutral-500 font-mono outline-none transition-all focus:ring-1 focus:ring-emerald-500/30"
                />
                <div className="absolute left-4 top-1/2 -translate-y-1/2 text-neutral-500">
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                  </svg>
                </div>
                <div className="absolute right-3 top-1/2 -translate-y-1/2">
                  <button
                    type="submit"
                    disabled={isAnalyzing || !searchQuery.trim()}
                    className="bg-emerald-500 text-neutral-950 hover:bg-emerald-400 disabled:bg-neutral-800 disabled:text-neutral-600 font-semibold text-xs px-4 py-2 rounded-lg transition-all shadow-[0_0_15px_rgba(16,185,129,0.2)] hover:shadow-[0_0_20px_rgba(16,185,129,0.4)] tracking-wide uppercase disabled:shadow-none"
                  >
                    {isAnalyzing ? "Analyzing..." : "Analyze"}
                  </button>
                </div>
              </div>
            </div>

            {/* Quick-fill tags */}
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-xs font-mono text-neutral-500">Demo Profiles:</span>
              {demoAddresses.map((demo) => (
                <button
                  key={demo.label}
                  type="button"
                  onClick={() => setSearchQuery(demo.address)}
                  disabled={isAnalyzing}
                  className="text-xs px-3 py-1.5 rounded-lg bg-neutral-950 border border-neutral-800 hover:border-neutral-700 hover:text-emerald-400 transition-all font-mono"
                >
                  {demo.label}
                </button>
              ))}
            </div>
          </form>

          {/* Running Analysis Screen */}
          {isAnalyzing && (
            <div className="mt-8 border-t border-neutral-800/80 pt-6 space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono text-neutral-400 uppercase tracking-wider">Agent Forensic Engine Status:</span>
                <span className="text-xs font-mono text-emerald-400 animate-pulse">Processing...</span>
              </div>
              
              <div className="bg-neutral-950 rounded-xl p-4 border border-neutral-800/60 font-mono text-xs text-neutral-300 space-y-2.5 shadow-inner">
                {simulationSteps.slice(0, analysisStep + 1).map((step, idx) => (
                  <div key={idx} className="flex items-start gap-2.5 animate-fadeIn">
                    <span className="text-emerald-500 font-semibold">✓</span>
                    <span className={idx === analysisStep ? "text-emerald-400 font-medium" : "text-neutral-400"}>
                      {step}
                    </span>
                  </div>
                ))}
                <div className="flex items-center gap-2 text-neutral-500 mt-2">
                  <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-ping" />
                  <span>Computing risk matrix...</span>
                </div>
              </div>
            </div>
          )}

          {/* Simulated Tracing Dashboard */}
          {showResults && !isAnalyzing && (
            <div className="mt-8 border-t border-neutral-800/80 pt-8 space-y-6 animate-fadeIn">
              <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 bg-neutral-950/80 p-5 rounded-xl border border-neutral-800">
                <div className="space-y-1">
                  <span className="text-xs font-mono text-neutral-500 uppercase tracking-widest block">TARGET WALLET</span>
                  <span className="text-sm font-mono text-emerald-400 break-all select-all block">{searchQuery}</span>
                </div>
                <div className="flex items-center gap-3">
                  <div className="text-right">
                    <span className="text-[10px] font-mono text-neutral-500 block uppercase">AML RISK</span>
                    <span className={`text-xl font-bold font-mono ${searchQuery.toLowerCase().includes("77777") ? "text-red-500" : searchQuery.toLowerCase().includes("3f5ce") ? "text-emerald-500" : "text-amber-500"}`}>
                      {searchQuery.toLowerCase().includes("77777") ? "94/100 (HIGH)" : searchQuery.toLowerCase().includes("3f5ce") ? "12/100 (LOW)" : "58/100 (MEDIUM)"}
                    </span>
                  </div>
                  <div className={`w-12 h-12 rounded-full border-2 flex items-center justify-center font-bold font-mono ${searchQuery.toLowerCase().includes("77777") ? "border-red-500/20 bg-red-500/10 text-red-400" : searchQuery.toLowerCase().includes("3f5ce") ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-400" : "border-amber-500/20 bg-amber-500/10 text-amber-400"}`}>
                    {searchQuery.toLowerCase().includes("77777") ? "🚨" : searchQuery.toLowerCase().includes("3f5ce") ? "✅" : "⚠️"}
                  </div>
                </div>
              </div>

              {/* Traced Output Simulation */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div className="bg-neutral-950/50 border border-neutral-800 rounded-xl p-5 space-y-4">
                  <h4 className="text-xs font-mono text-neutral-400 uppercase tracking-widest border-b border-neutral-800/80 pb-2">Forensic Insights</h4>
                  <ul className="text-xs space-y-3 font-mono">
                    <li className="flex items-start justify-between gap-3 text-neutral-300">
                      <span>Mixer Interactivity:</span>
                      <span className={searchQuery.toLowerCase().includes("77777") ? "text-red-400 font-semibold" : "text-neutral-400"}>
                        {searchQuery.toLowerCase().includes("77777") ? "Direct Connection" : "None Detected"}
                      </span>
                    </li>
                    <li className="flex items-start justify-between gap-3 text-neutral-300">
                      <span>Hop Count to Mixer:</span>
                      <span className="text-neutral-400">{searchQuery.toLowerCase().includes("77777") ? "1 Hop" : "N/A"}</span>
                    </li>
                    <li className="flex items-start justify-between gap-3 text-neutral-300">
                      <span>Exchange Activity:</span>
                      <span className="text-neutral-400">{searchQuery.toLowerCase().includes("3f5ce") ? "Binance Hot Wallet (100%)" : "Indirect / Layered"}</span>
                    </li>
                    <li className="flex items-start justify-between gap-3 text-neutral-300">
                      <span>Primary Currency:</span>
                      <span className="text-neutral-400">ETH / ERC-20</span>
                    </li>
                  </ul>
                </div>

                <div className="bg-neutral-950/50 border border-neutral-800 rounded-xl p-5 space-y-4">
                  <h4 className="text-xs font-mono text-neutral-400 uppercase tracking-widest border-b border-neutral-800/80 pb-2">Actionable Logs</h4>
                  <div className="space-y-2 text-[11px] font-mono leading-relaxed text-neutral-400 h-28 overflow-y-auto pr-1">
                    <div>[09:12:44] <span className="text-emerald-500">INFO</span> Address query resolved via public node APIs.</div>
                    <div>[09:12:45] <span className="text-blue-500">TRACE</span> Identified 42 outgoing transactional hops.</div>
                    {searchQuery.toLowerCase().includes("77777") && (
                      <div className="text-red-400 font-medium">[09:12:46] ALERT Found outgoing transfer of 25.0 ETH directly to Tornado Cash contract.</div>
                    )}
                    <div>[09:12:46] <span className="text-emerald-500">INFO</span> Agent report compiled successfully.</div>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Feature Cards Grid */}
        <section className="w-full mt-24 grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="bg-neutral-900/40 border border-neutral-800/60 rounded-xl p-6 backdrop-blur-sm hover:border-neutral-700/80 transition-all group">
            <div className="w-10 h-10 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 flex items-center justify-center mb-4 text-lg">
              🔍
            </div>
            <h3 className="font-semibold text-neutral-100 group-hover:text-emerald-400 transition-colors">Autonomous Wallet Tracing</h3>
            <p className="text-neutral-400 text-xs mt-2 leading-relaxed">
              Traces transaction chains across multi-layered addresses to construct target flow paths automatically.
            </p>
          </div>

          <div className="bg-neutral-900/40 border border-neutral-800/60 rounded-xl p-6 backdrop-blur-sm hover:border-neutral-700/80 transition-all group">
            <div className="w-10 h-10 rounded-lg bg-teal-500/10 border border-teal-500/20 text-teal-400 flex items-center justify-center mb-4 text-lg">
              ⚖️
            </div>
            <h3 className="font-semibold text-neutral-100 group-hover:text-teal-400 transition-colors">AML Heuristic Classification</h3>
            <p className="text-neutral-400 text-xs mt-2 leading-relaxed">
              Applies advanced risk logic to categorize wallet behavior and flag interactions with mixers or darknet markets.
            </p>
          </div>

          <div className="bg-neutral-900/40 border border-neutral-800/60 rounded-xl p-6 backdrop-blur-sm hover:border-neutral-700/80 transition-all group">
            <div className="w-10 h-10 rounded-lg bg-blue-500/10 border border-blue-500/20 text-blue-400 flex items-center justify-center mb-4 text-lg">
              📋
            </div>
            <h3 className="font-semibold text-neutral-100 group-hover:text-blue-400 transition-colors">AI Forensic Reports</h3>
            <p className="text-neutral-400 text-xs mt-2 leading-relaxed">
              Leverages large language models to format complex transactional trails into audit-ready compliance summaries.
            </p>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-neutral-900 mt-32 py-8 bg-neutral-950 text-center text-xs text-neutral-500 font-mono">
        <p>© 2026 On-Chain Forensics Agent. Powered by FastAPI, Next.js, and Structlog.</p>
      </footer>
    </div>
  );
}
