"use client";

import React, { useState, useEffect, useRef } from "react";
import { useParams, useRouter } from "next/navigation";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface TimelineEvent {
  timestamp: string;
  event: string;
  addresses_involved: string[];
}

interface ComplianceReport {
  executive_summary: string;
  timeline: TimelineEvent[];
  key_findings: string[];
  confidence_level: string;
  confidence_reasoning: string;
  recommended_next_steps: string[];
}

interface WalletItem {
  address: string;
  risk_score: number;
  entity_type: string;
  label: string | null;
}

interface InvestigationData {
  id: string;
  seed_address: string;
  status: string;
  risk_score: number | null;
  report_json: {
    wallets?: WalletItem[];
    report?: ComplianceReport;
    error?: string;
    error_type?: string;
  } | null;
  created_at: string;
}

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export default function InvestigationDetail() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;

  const [data, setData] = useState<InvestigationData | null>(null);
  const [report, setReport] = useState<ComplianceReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Terminal logging states
  const [terminalLogs, setTerminalLogs] = useState<string[]>([]);
  const terminalLogsEndRef = useRef<HTMLDivElement | null>(null);

  // Chat console states
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [isChatSending, setIsChatSending] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const [copiedAddress, setCopiedAddress] = useState<string | null>(null);

  // 1. Loading logs animation helper
  const addLog = (text: string) => {
    const time = new Date().toISOString().split("T")[1].slice(0, 8);
    setTerminalLogs((prev) => [...prev, `[${time}] ${text}`]);
  };

  useEffect(() => {
    if (terminalLogsEndRef.current) {
      terminalLogsEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [terminalLogs]);

  useEffect(() => {
    if (chatEndRef.current) {
      chatEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [chatMessages]);

  // 2. Fetch/Poll status and read report results
  useEffect(() => {
    if (!id) return;

    let isMounted = true;
    let pollInterval: NodeJS.Timeout | null = null;
    let logInterval: NodeJS.Timeout | null = null;
    
    // Track logs added to avoid duplicates
    const addedLogKeys = new Set<string>();
    
    const addUniqueLog = (key: string, text: string) => {
      if (!addedLogKeys.has(key)) {
        addedLogKeys.add(key);
        addLog(text);
      }
    };

    addUniqueLog("init", "INFO: Initializing Forensic Reconnaissance Workspace...");

    let elapsed = 0;
    logInterval = setInterval(() => {
      elapsed += 1;
      if (elapsed === 1) addUniqueLog("sync", "INFO: Contacting RPC and Etherscan nodes for seed history...");
      if (elapsed === 3) addUniqueLog("bfs", "TRACE: Traversing transaction adjacency list (BFS)...");
      if (elapsed === 5) addUniqueLog("detectors", "INFO: Running structuring, peel-chain, and mixer-contact detectors...");
      if (elapsed === 7) addUniqueLog("flags", "ALERT: Anomalies indexed against sanctioned entity lists.");
      if (elapsed === 9) addUniqueLog("ai_agent", "INFO: Invoking AI compliance report compiler agent...");
      if (elapsed === 11) addUniqueLog("react_loop", "INFO: Spawning ReAct loop with get_flagged_patterns...");
      if (elapsed === 13) addUniqueLog("history", "INFO: Spawning ReAct loop with get_wallet_history...");
    }, 1000);

    const fetchInvestigation = async () => {
      try {
        const response = await fetch(`${API_BASE_URL}/api/investigations/${id}`);
        if (!response.ok) {
          if (response.status === 404) {
            throw new Error(`Investigation with ID ${id} not found.`);
          }
          throw new Error("Failed to fetch investigation status.");
        }

        const invData: InvestigationData = await response.json();
        if (!isMounted) return;
        
        setData(invData);

        if (invData.status === "complete") {
          if (invData.report_json && invData.report_json.report) {
            addUniqueLog("success", "SUCCESS: Forensic Compliance Report generated successfully.");
            setReport(invData.report_json.report);
            
            // Clear intervals
            if (pollInterval) clearInterval(pollInterval);
            if (logInterval) clearInterval(logInterval);
            
            // Wait briefly for the success log to be seen before rendering dashboard
            setTimeout(() => {
              if (isMounted) setLoading(false);
            }, 800);
          } else {
            // Completed but no report compiled? Trigger fallback
            throw new Error("Investigation completed but no compliance report was found.");
          }
        } else if (invData.status === "failed") {
          const errorMsg = invData.report_json?.error || "Background forensic execution failed.";
          addUniqueLog("failed", `ERROR: Forensic Agent execution failed. Code: ${invData.report_json?.error_type || "UNKNOWN"}`);
          
          if (pollInterval) clearInterval(pollInterval);
          if (logInterval) clearInterval(logInterval);
          
          setErrorMsg(errorMsg);
        }
      } catch (err: any) {
        console.error(err);
        if (isMounted) {
          setErrorMsg(err.message || "Connection error to the backend database.");
          if (pollInterval) clearInterval(pollInterval);
          if (logInterval) clearInterval(logInterval);
        }
      }
    };

    // Initial fetch
    fetchInvestigation();

    // Poll every 1.5 seconds
    pollInterval = setInterval(fetchInvestigation, 1500);

    return () => {
      isMounted = false;
      if (pollInterval) clearInterval(pollInterval);
      if (logInterval) clearInterval(logInterval);
    };
  }, [id]);

  // 3. Handle sending chat message
  const handleSendChat = async (messageText: string) => {
    if (!messageText.trim() || isChatSending) return;
    setChatError(null);
    setIsChatSending(true);

    const newMsg: ChatMessage = { role: "user", content: messageText };
    setChatMessages((prev) => [...prev, newMsg]);
    setChatInput("");

    try {
      const response = await fetch(`${API_BASE_URL}/api/investigations/${id}/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          message: messageText,
          conversation_history: chatMessages
        })
      });

      if (!response.ok) {
        let detail = "Failed to transmit message to chat agent.";
        try {
          const errData = await response.json();
          detail = errData.detail || detail;
        } catch {
          // ignore
        }
        throw new Error(detail);
      }

      const chatResponse = await response.json();
      setChatMessages(chatResponse.conversation_history);
    } catch (err: any) {
      console.error(err);
      setChatError(err.message || "Failed to connect to conversational chat agent.");
    } finally {
      setIsChatSending(false);
    }
  };

  const handleCopy = (addr: string) => {
    navigator.clipboard.writeText(addr);
    setCopiedAddress(addr);
    setTimeout(() => setCopiedAddress(null), 2000);
  };

  // Color mapping utilities
  const getRiskColor = (score: number | null): { text: string; bg: string; border: string } => {
    if (score === null) return { text: "text-neutral-400", bg: "bg-neutral-900", border: "border-neutral-800" };
    if (score >= 70) return { text: "text-red-400", bg: "bg-red-950/30", border: "border-red-900/50" };
    if (score >= 30) return { text: "text-amber-400", bg: "bg-amber-950/30", border: "border-amber-900/50" };
    return { text: "text-emerald-400", bg: "bg-emerald-950/30", border: "border-emerald-900/50" };
  };

  const getConfidenceColor = (level: string): string => {
    switch (level.toLowerCase()) {
      case "high":
        return "text-red-400 bg-red-950/30 border-red-900/50";
      case "medium":
        return "text-amber-400 bg-amber-950/30 border-amber-900/50";
      default:
        return "text-emerald-400 bg-emerald-950/30 border-emerald-900/50";
    }
  };

  // 4. Render Loading Terminal
  if (loading) {
    return (
      <div className="min-h-screen bg-neutral-950 text-neutral-100 font-mono flex flex-col justify-between selection:bg-emerald-500 selection:text-neutral-950">
        <header className="border-b border-neutral-800 bg-neutral-950 px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button onClick={() => router.push("/")} className="w-6 h-6 rounded bg-emerald-500 flex items-center justify-center font-bold text-neutral-950 text-sm">
              ØF
            </button>
            <span className="font-semibold tracking-tight text-neutral-200">
              ON-CHAIN FORENSICS CORE
            </span>
          </div>
        </header>

        <main className="max-w-4xl w-full mx-auto px-6 py-12 flex-1 flex flex-col justify-center">
          <div className="border border-neutral-800 rounded bg-neutral-950/80 shadow-2xl overflow-hidden flex flex-col h-[500px]">
            <div className="bg-neutral-900 px-4 py-2.5 border-b border-neutral-800 flex items-center justify-between">
              <span className="text-xs text-neutral-400 tracking-wider">FORENSIC_COMPILE_LOGS.txt</span>
              <div className="flex gap-1.5">
                <div className="w-2.5 h-2.5 rounded-full bg-neutral-850 animate-pulse" />
                <div className="w-2.5 h-2.5 rounded-full bg-emerald-500/20 animate-ping" />
              </div>
            </div>
            
            <div className="flex-1 p-5 overflow-y-auto space-y-2 text-xs text-neutral-300">
              {terminalLogs.map((log, idx) => {
                let colorClass = "text-neutral-400";
                if (log.includes("ALERT")) colorClass = "text-amber-400";
                if (log.includes("SUCCESS")) colorClass = "text-emerald-400 font-bold";
                if (log.includes("ERROR")) colorClass = "text-red-400 font-bold";
                
                return (
                  <div key={idx} className={`${colorClass} leading-relaxed`}>
                    {log}
                  </div>
                );
              })}
              {!errorMsg && (
                <div className="flex items-center gap-2 text-neutral-500 mt-2">
                  <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-ping" />
                  <span>Agent reasoning in progress...</span>
                </div>
              )}

              {errorMsg && (
                <div className="border border-red-900 bg-red-950/20 text-red-400 p-4 rounded mt-4 space-y-3 font-sans leading-relaxed">
                  <div className="font-bold font-mono">FORENSIC AGENT ERROR CRITICAL:</div>
                  <div>{errorMsg}</div>
                  <div className="pt-2">
                    <button
                      onClick={() => window.location.reload()}
                      className="bg-red-500/20 border border-red-500/40 hover:bg-red-500/30 text-red-400 text-xs px-4 py-2 rounded font-mono transition-all"
                    >
                      RETRY_COMPILE
                    </button>
                    <button
                      onClick={() => router.push("/")}
                      className="bg-neutral-800 hover:bg-neutral-750 text-neutral-300 text-xs px-4 py-2 rounded font-mono transition-all ml-3"
                    >
                      RETURN_HOME
                    </button>
                  </div>
                </div>
              )}
              <div ref={terminalLogsEndRef} />
            </div>
          </div>
        </main>
        
        <footer className="border-t border-neutral-900 py-6 bg-neutral-950 text-center text-xs text-neutral-600">
          LOGS_RECONNAISSANCE_RUNNING
        </footer>
      </div>
    );
  }

  // 5. Render Main Dashboard Workspace
  const seedRiskColors = getRiskColor(data?.risk_score ?? 0);
  const confidenceColors = getConfidenceColor(report?.confidence_level ?? "low");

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
              WORKSPACE: {data?.id}
            </span>
          </div>
        </div>
        <button
          onClick={() => router.push("/")}
          className="text-xs text-neutral-400 hover:text-neutral-200 border border-neutral-800 bg-neutral-900 px-3 py-1.5 rounded transition-all"
        >
          NEW_SEARCH
        </button>
      </header>

      {/* Main Grid */}
      <main className="max-w-7xl w-full mx-auto px-6 py-8 space-y-8 flex-1">
        
        {/* Workspace Title & Score Cards */}
        <div className="border border-neutral-800 bg-neutral-900/40 rounded p-6 flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
          <div className="space-y-1">
            <span className="text-[10px] text-neutral-500 tracking-wider block uppercase">TARGET_SEED_WALLET:</span>
            <div className="flex items-center gap-2">
              <span className="text-sm font-bold text-neutral-200 break-all select-all">
                {data?.seed_address}
              </span>
              <button
                onClick={() => handleCopy(data?.seed_address || "")}
                className="text-xs text-neutral-500 hover:text-neutral-300 border border-neutral-800 bg-neutral-950 p-1.5 rounded"
              >
                {copiedAddress === data?.seed_address ? "COPIED" : "COPY"}
              </button>
            </div>
          </div>
          
          <div className="flex items-center gap-4">
            <div className="p-3 border border-neutral-800 bg-neutral-950 rounded text-center min-w-[120px]">
              <span className="text-[9px] text-neutral-500 block uppercase mb-1">AGGREGATE_RISK</span>
              <span className={`text-lg font-bold ${seedRiskColors.text}`}>
                {data?.risk_score ?? 0}/100
              </span>
            </div>
            
            <div className={`p-3 border rounded text-center min-w-[140px] ${confidenceColors}`}>
              <span className="text-[9px] text-neutral-500 block uppercase mb-1">AI_CONFIDENCE</span>
              <span className="text-sm font-bold uppercase">
                {report?.confidence_level}
              </span>
            </div>
          </div>
        </div>

        {/* Dashboard Grid split: Summary vs Timeline */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          
          {/* Left panel: Summary & Findings */}
          <div className="lg:col-span-7 space-y-8">
            
            {/* Executive Summary */}
            <section className="border border-neutral-800 bg-neutral-900/30 rounded p-6">
              <h2 className="text-xs font-bold text-neutral-400 uppercase tracking-widest border-b border-neutral-800/80 pb-2 mb-4">
                I. EXECUTIVE_SUMMARY
              </h2>
              <p className="text-sm text-neutral-300 font-sans leading-relaxed whitespace-pre-wrap">
                {report?.executive_summary}
              </p>
              
              <div className="mt-4 pt-4 border-t border-neutral-850">
                <span className="text-[10px] text-neutral-500 tracking-wider block mb-1">CONFIDENCE_REASONING:</span>
                <p className="text-xs text-neutral-400 font-sans leading-relaxed italic">
                  "{report?.confidence_reasoning}"
                </p>
              </div>
            </section>

            {/* Key Findings */}
            <section className="border border-neutral-800 bg-neutral-900/30 rounded p-6">
              <h2 className="text-xs font-bold text-neutral-400 uppercase tracking-widest border-b border-neutral-800/80 pb-2 mb-4">
                II. KEY_FINDINGS
              </h2>
              <ul className="space-y-3 font-sans text-sm text-neutral-300">
                {report?.key_findings.map((finding, idx) => (
                  <li key={idx} className="flex gap-2 items-start leading-relaxed">
                    <span className="text-emerald-500 font-mono font-bold mt-0.5">•</span>
                    <span>{finding}</span>
                  </li>
                ))}
              </ul>
            </section>

            {/* Recommended Next Steps */}
            <section className="border border-neutral-800 bg-neutral-900/30 rounded p-6">
              <h2 className="text-xs font-bold text-neutral-400 uppercase tracking-widest border-b border-neutral-800/80 pb-2 mb-4">
                III. RECOMMENDATIONS_CHECKLIST
              </h2>
              <div className="space-y-3.5 font-sans text-sm text-neutral-300">
                {report?.recommended_next_steps.map((step, idx) => (
                  <label key={idx} className="flex items-start gap-3 select-none cursor-pointer group">
                    <input
                      type="checkbox"
                      className="accent-emerald-500 w-4 h-4 rounded border border-neutral-850 bg-neutral-950 mt-0.5"
                    />
                    <span className="group-hover:text-neutral-200 transition-colors">
                      {step}
                    </span>
                  </label>
                ))}
              </div>
            </section>

          </div>

          {/* Right panel: Chronological Timeline */}
          <div className="lg:col-span-5">
            <section className="border border-neutral-800 bg-neutral-900/30 rounded p-6 h-full flex flex-col">
              <h2 className="text-xs font-bold text-neutral-400 uppercase tracking-widest border-b border-neutral-800/80 pb-2 mb-6">
                IV. NARRATIVE_TIMELINE
              </h2>
              
              <div className="flex-1 relative pl-5 border-l border-neutral-800 space-y-6 pb-2">
                {report?.timeline.map((event, idx) => (
                  <div key={idx} className="relative space-y-2">
                    
                    {/* Vertical Timeline Dot */}
                    <div className="absolute -left-[26px] top-1.5 w-3 h-3 rounded-full bg-emerald-500 border-2 border-neutral-950" />
                    
                    <span className="text-[10px] text-neutral-500 font-mono block">
                      {event.timestamp}
                    </span>
                    
                    <div className="p-4 border border-neutral-800 bg-neutral-950 rounded space-y-3">
                      <p className="text-xs text-neutral-300 font-sans leading-relaxed">
                        {event.event}
                      </p>
                      
                      {event.addresses_involved.length > 0 && (
                        <div className="pt-2 border-t border-neutral-900 space-y-1.5">
                          <span className="text-[9px] text-neutral-500 uppercase tracking-widest block">INVOLVED_ENTITIES:</span>
                          <div className="flex flex-col gap-1">
                            {event.addresses_involved.map((addr) => (
                              <div key={addr} className="flex items-center justify-between gap-2 text-[10px]">
                                <span className="text-neutral-400 break-all select-all font-mono">
                                  {addr}
                                </span>
                                <button
                                  onClick={() => handleCopy(addr)}
                                  className="text-[9px] text-neutral-500 hover:text-neutral-300 bg-neutral-900 px-1.5 py-0.5 rounded"
                                >
                                  {copiedAddress === addr ? "COPIED" : "COPY"}
                                </button>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>

                  </div>
                ))}
              </div>

            </section>
          </div>

        </div>

        {/* Chat follow-up Console Container */}
        <section className="border border-neutral-800 bg-neutral-900/30 rounded p-6">
          <h2 className="text-xs font-bold text-neutral-400 uppercase tracking-widest border-b border-neutral-800/80 pb-2 mb-4">
            V. CONVERSATIONAL_FOLLOW_UP
          </h2>
          
          <div className="flex flex-col h-[400px] border border-neutral-850 bg-neutral-950 rounded overflow-hidden">
            
            {/* Messages Screen */}
            <div className="flex-1 p-5 overflow-y-auto space-y-4 text-xs">
              <div className="text-neutral-500 italic font-sans leading-relaxed">
                Consult with the AI compliance investigator about the timeline, suspicious transaction flows, or pattern specifics. Only answers grounded in this investigation workspace data will be resolved.
              </div>
              
              {chatMessages.map((msg, idx) => (
                <div
                  key={idx}
                  className={`flex flex-col space-y-1 ${msg.role === "user" ? "items-end" : "items-start"}`}
                >
                  <span className="text-[9px] text-neutral-500 uppercase tracking-widest">
                    {msg.role === "user" ? "OPERATOR" : "COMPLIANCE_AGENT"}
                  </span>
                  
                  <div
                    className={`p-3.5 rounded max-w-[85%] whitespace-pre-wrap font-sans leading-relaxed ${
                      msg.role === "user"
                        ? "bg-neutral-850 text-neutral-200 border border-neutral-800"
                        : "bg-neutral-900 text-neutral-300 border border-neutral-800"
                    }`}
                  >
                    {msg.content}
                  </div>
                </div>
              ))}

              {isChatSending && (
                <div className="flex flex-col space-y-1 items-start">
                  <span className="text-[9px] text-neutral-500 uppercase">COMPLIANCE_AGENT</span>
                  <div className="p-3.5 rounded bg-neutral-900 border border-neutral-800 text-neutral-500 animate-pulse font-sans">
                    Analyzing database metrics and compiling response...
                  </div>
                </div>
              )}

              {chatError && (
                <div className="bg-red-500/10 border border-red-500/20 text-red-400 p-3.5 rounded">
                  <span className="font-bold">AGENT ERROR:</span> {chatError}
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            {/* Quick Queries Prompts */}
            <div className="px-5 py-2.5 border-t border-neutral-900/60 bg-neutral-900/10 flex flex-wrap gap-2.5 items-center">
              <span className="text-[9px] text-neutral-500 uppercase">QUICK_QUERIES:</span>
              <button
                onClick={() => handleSendChat(`Why is wallet ${data?.seed_address} flagged?`)}
                disabled={isChatSending}
                className="text-[10px] text-neutral-400 hover:text-neutral-200 bg-neutral-900 hover:bg-neutral-850 px-2.5 py-1 rounded transition-all border border-neutral-850"
              >
                "Why is wallet flagged?"
              </button>
              <button
                onClick={() => handleSendChat("Which wallet in this graph has the highest risk score and why?")}
                disabled={isChatSending}
                className="text-[10px] text-neutral-400 hover:text-neutral-200 bg-neutral-900 hover:bg-neutral-850 px-2.5 py-1 rounded transition-all border border-neutral-850"
              >
                "Highest risk wallet?"
              </button>
              <button
                onClick={() => handleSendChat("What's the total amount that moved through the transactions?")}
                disabled={isChatSending}
                className="text-[10px] text-neutral-400 hover:text-neutral-200 bg-neutral-900 hover:bg-neutral-850 px-2.5 py-1 rounded transition-all border border-neutral-850"
              >
                "Total volume moved?"
              </button>
            </div>

            {/* Input Line */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSendChat(chatInput);
              }}
              className="border-t border-neutral-850 bg-neutral-950 p-3 flex gap-3"
            >
              <div className="flex-1 bg-neutral-900 border border-neutral-800 focus-within:border-emerald-500/50 rounded flex items-center px-3.5 transition-all">
                <span className="text-emerald-500 text-xs mr-2 font-bold select-none">&gt;</span>
                <input
                  type="text"
                  placeholder="Ask a follow-up question..."
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  disabled={isChatSending}
                  className="flex-1 bg-transparent py-3 text-xs text-neutral-200 outline-none placeholder-neutral-700"
                />
              </div>
              <button
                type="submit"
                disabled={isChatSending || !chatInput.trim()}
                className="bg-emerald-500 text-neutral-950 hover:bg-emerald-400 disabled:bg-neutral-850 disabled:text-neutral-700 font-bold text-xs px-6 py-3 rounded transition-all uppercase tracking-wider"
              >
                SEND
              </button>
            </form>

          </div>
        </section>

      </main>

      {/* Footer */}
      <footer className="border-t border-neutral-900 py-6 bg-neutral-950/50 text-center text-xs text-neutral-600 tracking-wider">
        CORE_FORENSICS_SYSTEM_LOCAL_SESSION | VER: 1.0.0
      </footer>
    </div>
  );
}
