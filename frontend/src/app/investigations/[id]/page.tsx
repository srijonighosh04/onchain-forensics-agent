"use client";

import React, { useState, useEffect, useRef, useMemo } from "react";
import { useParams, useRouter } from "next/navigation";
import cytoscape from "cytoscape";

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

interface FlaggedPatternItem {
  id: number;
  pattern_type: string;
  involved_addresses: string[];
  severity: number;
  description: string;
}

interface InvestigationData {
  id: string;
  seed_address: string;
  status: string;
  risk_score: number | null;
  report_json: {
    wallets?: WalletItem[];
    report?: ComplianceReport;
    flagged_patterns?: FlaggedPatternItem[];
    chat_history?: ChatMessage[];
    error?: string;
    error_type?: string;
  } | null;
  created_at: string;
}

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

interface GraphNode {
  id: string;
  label: string | null;
  entity_type: string | null;
  risk_score: number;
}

interface GraphEdge {
  source: string;
  target: string;
  tx_hash: string;
  value: string;
  timestamp: string | null;
  token: string | null;
}

interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export default function InvestigationDetail() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;

  const [data, setData] = useState<InvestigationData | null>(null);
  const [report, setReport] = useState<ComplianceReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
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

  // Terminal logging states
  const [terminalLogs, setTerminalLogs] = useState<string[]>([]);
  const terminalLogsEndRef = useRef<HTMLDivElement | null>(null);

  // Chat console states
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [isChatSending, setIsChatSending] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [chatOpen, setChatOpen] = useState(false);
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const [copiedAddress, setCopiedAddress] = useState<string | null>(null);

  // Graph states
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [graphLoading, setGraphLoading] = useState(false);
  const [graphError, setGraphError] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<any | null>(null);
  const [hoveredEdge, setHoveredEdge] = useState<any | null>(null);
  const [simplifyGraph, setSimplifyGraph] = useState(false);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);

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
  }, [chatMessages, chatOpen]);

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

  // Load chat history from report_json on data fetch
  useEffect(() => {
    if (data?.report_json?.chat_history) {
      setChatMessages(data.report_json.chat_history);
    } else {
      setChatMessages([]);
    }
  }, [data]);

  // Fetch Graph Data
  useEffect(() => {
    if (!data?.seed_address) return;

    let isMounted = true;
    const fetchGraph = async () => {
      setGraphLoading(true);
      setGraphError(null);
      try {
        const response = await fetch(`${API_BASE_URL}/api/investigations/${data.seed_address}/graph`);
        if (!response.ok) {
          throw new Error("Failed to load transaction network graph.");
        }
        const gData = await response.json();
        if (isMounted) {
          setGraphData(gData);
        }
      } catch (err: any) {
        console.error(err);
        if (isMounted) {
          setGraphError(err.message || "Error fetching graph data.");
        }
      } finally {
        if (isMounted) {
          setGraphLoading(false);
        }
      }
    };

    fetchGraph();
    return () => {
      isMounted = false;
    };
  }, [data?.seed_address]);

  // Handle sending chat message
  const handleSendChat = async (messageText: string) => {
    if (!messageText.trim() || isChatSending) return;
    setChatError(null);
    setIsChatSending(true);

    const newMsg: ChatMessage = { role: "user", content: messageText };
    const updatedMessages = [...chatMessages, newMsg];
    setChatMessages(updatedMessages);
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
  const getRiskColor = (score: number | null): { text: string; bg: string; border: string; hex: string } => {
    if (score === null) return { text: "text-neutral-400", bg: "bg-neutral-900", border: "border-neutral-800", hex: "#737373" };
    if (score >= 70) return { text: "text-red-400", bg: "bg-red-950/30", border: "border-red-900/50", hex: "#ef4444" };
    if (score >= 30) return { text: "text-amber-400", bg: "bg-amber-950/30", border: "border-amber-900/50", hex: "#f59e0b" };
    return { text: "text-emerald-400", bg: "bg-emerald-950/30", border: "border-emerald-900/50", hex: "#10b981" };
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

  // Risk scores lookup maps for graph overrides
  const walletsRiskMap = useMemo(() => {
    const map: Record<string, number> = {};
    if (data?.report_json?.wallets) {
      data.report_json.wallets.forEach((w) => {
        map[w.address.toLowerCase()] = w.risk_score;
      });
    }
    return map;
  }, [data?.report_json?.wallets]);

  const walletsEntityMap = useMemo(() => {
    const map: Record<string, { entity_type: string; label: string | null }> = {};
    if (data?.report_json?.wallets) {
      data.report_json.wallets.forEach((w) => {
        map[w.address.toLowerCase()] = {
          entity_type: w.entity_type,
          label: w.label
        };
      });
    }
    return map;
  }, [data?.report_json?.wallets]);

  // Simplify graph: hide low-risk leaf nodes (degree <= 1 and risk_score < 30)
  const nodesToRender = useMemo(() => {
    if (!graphData) return [];
    if (!simplifyGraph) return graphData.nodes;

    // Calculate connections mapping
    const connMap: Record<string, Set<string>> = {};
    graphData.edges.forEach((e) => {
      const u = e.source.toLowerCase();
      const v = e.target.toLowerCase();
      if (!connMap[u]) connMap[u] = new Set();
      if (!connMap[v]) connMap[v] = new Set();
      connMap[u].add(v);
      connMap[v].add(u);
    });

    return graphData.nodes.filter((node) => {
      const addr = node.id.toLowerCase();
      // Keep seed address
      if (addr === data?.seed_address?.toLowerCase()) return true;

      // Keep if high risk score
      const score = walletsRiskMap[addr] ?? node.risk_score ?? 0;
      if (score >= 30) return true;

      // Keep if it is not a leaf node (degree > 1)
      const degree = connMap[addr]?.size ?? 0;
      if (degree <= 1) return false;

      return true;
    });
  }, [graphData, simplifyGraph, walletsRiskMap, data?.seed_address]);

  const edgesToRender = useMemo(() => {
    if (!graphData) return [];
    const activeNodes = new Set(nodesToRender.map((n) => n.id.toLowerCase()));
    return graphData.edges.filter((e) =>
      activeNodes.has(e.source.toLowerCase()) && activeNodes.has(e.target.toLowerCase())
    );
  }, [graphData, nodesToRender]);

  // Format Cytoscape elements
  const cyElements = useMemo(() => {
    const elements: cytoscape.ElementDefinition[] = [];

    // Add nodes
    nodesToRender.forEach((node) => {
      const addr = node.id.toLowerCase();
      const isSeed = addr === data?.seed_address?.toLowerCase();
      const score = walletsRiskMap[addr] ?? node.risk_score ?? 0;
      
      const details = walletsEntityMap[addr] || {
        entity_type: node.entity_type || "unknown",
        label: node.label || null
      };

      const entityType = details.entity_type.toLowerCase();
      const label = details.label;

      const riskColorObj = getRiskColor(score);
      const color = riskColorObj.hex;

      // Size ranges from 18px to 38px
      const size = 18 + (score / 100) * 20;

      // Node shape and outlines by entity type
      let shape: cytoscape.NodeDataDefinition["shape"] = "ellipse";
      let borderColor = "#171717"; // neutral-900
      let borderWidth = 1;

      if (entityType === "sanctioned") {
        shape = "hexagon";
        borderColor = "#ef4444";
        borderWidth = 2.5;
      } else if (entityType === "mixer") {
        shape = "diamond";
        borderColor = "#c084fc"; // light purple
        borderWidth = 2;
      } else if (entityType === "exchange") {
        shape = "rectangle";
        borderColor = "#60a5fa"; // light blue
        borderWidth = 2;
      }

      if (isSeed) {
        borderWidth = 3;
        borderColor = "#10b981"; // neon green outline for seed target
      }

      const truncated = `${node.id.slice(0, 6)}...${node.id.slice(-4)}`;
      const displayLabel = label ? `${label} (${truncated})` : truncated;

      elements.push({
        group: "nodes",
        data: {
          id: node.id,
          truncatedAddress: displayLabel,
          address: node.id,
          risk_score: score,
          entity_type: details.entity_type,
          label: label,
          color: color,
          size: size,
          shape: shape,
          borderColor: borderColor,
          borderWidth: borderWidth,
          isSeed: isSeed
        }
      });
    });

    // Add edges
    edgesToRender.forEach((edge, index) => {
      // Parse value to float for width scaling
      let floatVal = 0;
      try {
        if (edge.value) {
          if (edge.value.toString().length > 15) {
            floatVal = parseFloat(edge.value) / 1e18;
          } else {
            floatVal = parseFloat(edge.value);
          }
        }
      } catch {
        // fallback
      }

      // Scaling scale: min width 1.5px, max 8px
      const width = Math.min(8, 1.5 + Math.log10(Math.max(1, floatVal)) * 1.5);

      elements.push({
        group: "edges",
        data: {
          id: `edge-${index}-${edge.tx_hash}`,
          source: edge.source,
          target: edge.target,
          tx_hash: edge.tx_hash,
          value: edge.value,
          token: edge.token || "ETH",
          timestamp: edge.timestamp,
          width: width
        }
      });
    });

    return elements;
  }, [nodesToRender, edgesToRender, walletsRiskMap, walletsEntityMap, data?.seed_address]);

  // Cytoscape instantiation
  useEffect(() => {
    if (!containerRef.current || cyElements.length === 0) return;

    if (cyRef.current) {
      cyRef.current.destroy();
    }

    const cyStylesheet: any[] = [
      {
        selector: "node",
        style: {
          "label": "data(truncatedAddress)",
          "color": "#a3a3a3", // neutral-400 text
          "font-size": "10px",
          "font-family": "monospace",
          "text-valign": "bottom",
          "text-margin-y": 6,
          "background-color": "data(color)",
          "width": "data(size)",
          "height": "data(size)",
          "border-width": "data(borderWidth)",
          "border-color": "data(borderColor)",
          "shape": "data(shape)",
          "transition-property": "background-color, width, height, border-width, border-color, opacity",
          "transition-duration": 0.2
        }
      },
      {
        selector: "edge",
        style: {
          "width": "data(width)",
          "line-color": "#525252", // neutral-600
          "target-arrow-color": "#525252",
          "target-arrow-shape": "triangle",
          "curve-style": "bezier",
          "control-point-step-size": 25,
          "opacity": 0.6,
          "transition-property": "line-color, target-arrow-color, opacity",
          "transition-duration": 0.2
        }
      },
      {
        selector: "edge:hover",
        style: {
          "line-color": "#10b981",
          "target-arrow-color": "#10b981",
          "opacity": 1.0
        }
      },
      {
        selector: ".dimmed",
        style: {
          "opacity": 0.2,
          "events": "no"
        }
      },
      {
        selector: ".highlighted",
        style: {
          "opacity": 1.0
        }
      }
    ];

    const cy = cytoscape({
      container: containerRef.current,
      elements: cyElements,
      style: cyStylesheet,
      layout: {
        name: "cose",
        idealEdgeLength: () => 90,
        nodeOverlap: 25,
        refresh: 20,
        fit: true,
        padding: 40,
        randomize: false,
        componentSpacing: 100,
        nodeRepulsion: () => 500000,
        edgeElasticity: () => 100,
        nestingFactor: 5,
        gravity: 80,
        numIter: 1000,
        initialTemp: 200,
        coolingFactor: 0.95,
        minTemp: 1.0
      } as any
    });

    cyRef.current = cy;

    // Node click handler
    cy.on("tap", "node", (evt) => {
      const node = evt.target;
      setSelectedNode(node.data());

      // Focus highlight neighborhood
      cy.elements().addClass("dimmed");
      node.closedNeighborhood().removeClass("dimmed").addClass("highlighted");
    });

    // Reset focus click handler
    cy.on("tap", (evt) => {
      if (evt.target === cy) {
        setSelectedNode(null);
        cy.elements().removeClass("dimmed highlighted");
      }
    });

    // Edge hover handlers
    cy.on("mouseover", "edge", (evt) => {
      const edge = evt.target;
      setHoveredEdge(edge.data());
    });

    cy.on("mouseout", "edge", () => {
      setHoveredEdge(null);
    });

    return () => {
      if (cyRef.current) {
        cyRef.current.destroy();
        cyRef.current = null;
      }
    };
  }, [cyElements]);

  // Filtered flagged patterns and timeline entries for clicked node
  const walletFlaggedPatterns = useMemo(() => {
    if (!selectedNode || !data?.report_json?.flagged_patterns) return [];
    const addr = selectedNode.address.toLowerCase();
    return data.report_json.flagged_patterns.filter((p) =>
      p.involved_addresses.some((val) => val.toLowerCase() === addr)
    );
  }, [selectedNode, data?.report_json?.flagged_patterns]);

  const walletTimelineEvents = useMemo(() => {
    if (!selectedNode || !report?.timeline) return [];
    const addr = selectedNode.address.toLowerCase();
    return report.timeline.filter((e) =>
      e.addresses_involved.some((val) => val.toLowerCase() === addr)
    );
  }, [selectedNode, report?.timeline]);

  // Parse chat messages text to find EVM addresses and tx hashes, making them clickable
  const parseMessageContent = (text: string) => {
    const regex = /(0x[a-fA-F0-9]{40,64})\b/g;
    
    if (!text) return "";

    const parts = text.split(regex);
    return parts.map((part, index) => {
      if (regex.test(part)) {
        const isTx = part.length === 66;
        if (isTx) {
          return (
            <a
              key={index}
              href={`https://etherscan.io/tx/${part}`}
              target="_blank"
              rel="noopener noreferrer"
              className="text-emerald-400 hover:text-emerald-300 hover:underline font-mono break-all inline"
              title="View Transaction on Etherscan"
            >
              {part.slice(0, 6)}...{part.slice(-4)} ↗
            </a>
          );
        } else {
          return (
            <button
              key={index}
              onClick={() => {
                if (cyRef.current) {
                  const node = cyRef.current.getElementById(part);
                  if (node && node.length > 0) {
                    setSelectedNode(node.data());
                    cyRef.current.elements().addClass("dimmed");
                    node.closedNeighborhood().removeClass("dimmed").addClass("highlighted");
                    (cyRef.current as any).animate({
                      center: node,
                      zoom: Math.max(cyRef.current.zoom(), 1.4)
                    }, { duration: 300 });
                  } else {
                    alert(`Address ${part} is not present in the current transaction graph view.`);
                  }
                }
              }}
              className="text-emerald-400 hover:text-emerald-300 hover:underline font-mono font-bold cursor-pointer inline bg-neutral-900 border border-neutral-800 px-1 py-0.5 rounded text-[10px]"
              title="Click to highlight in Transaction Graph"
            >
              {part.slice(0, 6)}...{part.slice(-4)}
            </button>
          );
        }
      }
      return part;
    });
  };

  // Utility format helpers
  const formatEthValue = (value: string | undefined): string => {
    if (!value) return "0 ETH";
    try {
      const val = parseFloat(value);
      if (isNaN(val)) return "0 ETH";
      if (value.toString().length > 15) {
        return `${(val / 1e18).toLocaleString(undefined, { maximumFractionDigits: 6 })} ETH`;
      }
      return `${val.toLocaleString(undefined, { maximumFractionDigits: 6 })} ETH`;
    } catch {
      return `${value} ETH`;
    }
  };

  const formatTimestamp = (ts: string | null | undefined): string => {
    if (!ts) return "N/A";
    try {
      const date = new Date(ts);
      if (isNaN(date.getTime())) return ts;
      return date.toLocaleString(undefined, { dateStyle: "short", timeStyle: "medium" });
    } catch {
      return ts;
    }
  };

  // SKELETON LOADERS: Render loading skeleton dashboards for completed investigations instead of scrolling terminal text
  const SkeletonCard = () => (
    <div className="border border-neutral-850 bg-neutral-900/10 rounded p-6 space-y-4 animate-pulse">
      <div className="h-3.5 bg-neutral-900 rounded w-1/4" />
      <div className="space-y-2">
        <div className="h-3 bg-neutral-900 rounded w-full" />
        <div className="h-3 bg-neutral-900 rounded w-5/6" />
        <div className="h-3 bg-neutral-900 rounded w-2/3" />
      </div>
    </div>
  );

  const SkeletonGraph = () => (
    <div className="border border-neutral-850 bg-neutral-900/10 rounded p-6 h-[500px] flex flex-col justify-between animate-pulse">
      <div className="flex justify-between items-center w-full">
        <div className="h-3.5 bg-neutral-900 rounded w-1/3" />
        <div className="h-6 bg-neutral-900 rounded w-16" />
      </div>
      <div className="flex-1 flex items-center justify-center">
        <div className="w-40 h-40 rounded-full border border-neutral-900 flex items-center justify-center relative">
          <div className="w-28 h-28 rounded-full border border-dashed border-neutral-900" />
          <div className="w-16 h-16 rounded-full border border-neutral-900" />
          <div className="absolute top-4 left-6 w-3 h-3 bg-neutral-900 rounded-full" />
          <div className="absolute bottom-6 right-8 w-3 h-3 bg-neutral-900 rounded-full" />
        </div>
      </div>
      <div className="h-8 bg-neutral-900 rounded w-1/2" />
    </div>
  );

  // Render Loader Skeleton screen (for complete investigations) or Terminal log screens (for in-progress/pending runs)
  if (loading) {
    if (data && data.status === "complete") {
      return (
        <div className="min-h-screen bg-neutral-950 text-neutral-100 font-mono flex flex-col justify-between selection:bg-emerald-500 selection:text-neutral-950">
          <header className="border-b border-neutral-800 bg-neutral-950 px-6 h-16 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="w-6 h-6 rounded bg-emerald-500 flex items-center justify-center font-bold text-neutral-950 text-sm">ØF</div>
              <span className="font-semibold tracking-tight text-neutral-200 text-xs">ON-CHAIN FORENSICS CORE</span>
            </div>
          </header>

          <main className="max-w-7xl w-full mx-auto px-6 py-8 space-y-8 flex-1 animate-pulse">
            <div className="border border-neutral-850 bg-neutral-900/10 rounded p-6 flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
              <div className="space-y-2 flex-1">
                <div className="h-3 bg-neutral-900 rounded w-16" />
                <div className="h-5 bg-neutral-900 rounded w-1/2" />
              </div>
              <div className="flex gap-4">
                <div className="h-10 bg-neutral-900 rounded w-24" />
                <div className="h-10 bg-neutral-900 rounded w-32" />
              </div>
            </div>

            <div className="grid grid-cols-1 xl:grid-cols-12 gap-8">
              <div className="xl:col-span-6 space-y-8">
                <SkeletonCard />
                <SkeletonCard />
                <SkeletonCard />
              </div>
              <div className="xl:col-span-6">
                <SkeletonGraph />
              </div>
            </div>
          </main>
          
          <footer className="border-t border-neutral-900 py-6 bg-neutral-950 text-center text-xs text-neutral-600">
            LOADING_FORENSIC_WORKSPACE_METRICS
          </footer>
        </div>
      );
    }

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

  // Render Completed Dashboard Workspace
  const seedRiskColors = getRiskColor(data?.risk_score ?? 0);
  const confidenceColors = getConfidenceColor(report?.confidence_level ?? "low");

  const totalNodesCount = graphData?.nodes?.length ?? 0;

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
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 text-xs font-mono select-none hidden md:flex mr-2">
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
          <button
            onClick={() => router.push("/history")}
            className="text-xs text-neutral-400 hover:text-neutral-200 border border-neutral-800 bg-neutral-900 px-3 py-1.5 rounded transition-all"
          >
            VIEW_HISTORY
          </button>
          <button
            onClick={() => router.push("/")}
            className="text-xs text-neutral-400 hover:text-neutral-200 border border-neutral-800 bg-neutral-900 px-3 py-1.5 rounded transition-all"
          >
            NEW_SEARCH
          </button>
        </div>
      </header>

      {/* Main Grid Wrapper */}
      <main className="max-w-7xl w-full mx-auto px-6 py-8 space-y-8 flex-1">
        
        {/* Workspace Title & Score Cards */}
        <div className="border border-neutral-800 bg-neutral-900/40 rounded p-6 flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
          <div className="space-y-1">
            <span className="text-[10px] text-neutral-500 tracking-wider block uppercase">TARGET_SEED_WALLET:</span>
            <div className="flex items-center gap-2">
              <span className="text-sm font-bold text-neutral-200 break-all select-all font-mono">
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

        {/* Dashboard Columns split: Written Narrative (Left) vs Interactive Graph Evidence (Right) */}
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-8 items-start">
          
          {/* LEFT: Written Report (Executive summary, Findings, Recommendations, Timeline) */}
          <div className="xl:col-span-6 space-y-8 animate-fade-in">
            
            {/* Executive Summary */}
            <section className="border border-neutral-800 bg-neutral-900/30 rounded p-6 shadow-sm">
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
            <section className="border border-neutral-800 bg-neutral-900/30 rounded p-6 shadow-sm">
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

            {/* Recommendations Checklist */}
            <section className="border border-neutral-800 bg-neutral-900/30 rounded p-6 shadow-sm">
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

            {/* Narrative Timeline */}
            <section className="border border-neutral-800 bg-neutral-900/30 rounded p-6 shadow-sm">
              <h2 className="text-xs font-bold text-neutral-400 uppercase tracking-widest border-b border-neutral-800/80 pb-2 mb-6">
                IV. NARRATIVE_TIMELINE
              </h2>
              
              <div className="relative pl-5 border-l border-neutral-800 space-y-6 pb-2">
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
                                  className="text-[9px] text-neutral-500 hover:text-neutral-300 bg-neutral-900 px-1.5 py-0.5 rounded border border-neutral-800/40"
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

          {/* RIGHT: Transaction Visualization Panel (Graph + Node info side-panel) */}
          <div className="xl:col-span-6 sticky top-20 space-y-6">
            
            <section className="border border-neutral-800 bg-neutral-900/30 rounded p-6 flex flex-col relative overflow-hidden shadow-xl min-h-[620px]">
              
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-neutral-800 pb-4 mb-4">
                <div>
                  <h2 className="text-xs font-bold text-neutral-400 uppercase tracking-widest block">
                    VI. TRANSACTION_FLOW_VISUALIZATION
                  </h2>
                  <span className="text-[9px] text-neutral-500 font-mono mt-0.5 block">
                    {"Directed multigraph of transactions (origins -> hops)"}
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  {/* Simplify Graph Toggle */}
                  <label className="flex items-center gap-2 text-[10px] text-neutral-400 cursor-pointer select-none bg-neutral-900 border border-neutral-800 px-2 py-1 rounded hover:text-neutral-200 transition-colors">
                    <input
                      type="checkbox"
                      checked={simplifyGraph}
                      onChange={(e) => setSimplifyGraph(e.target.checked)}
                      className="accent-emerald-500"
                    />
                    <span>SIMPLIFY_GRAPH</span>
                  </label>
                </div>
              </div>

              {/* Mobile Responsiveness Warning Notice */}
              <div className="xl:hidden px-3 py-2 mb-3 bg-neutral-900/60 border border-neutral-800 text-[10px] text-neutral-400 font-sans tracking-wide rounded">
                ℹ️ Mobile Notice: Transaction network graph is optimized for desktop viewports. Toggle SIMPLIFY_GRAPH or use zoom/pan controls to navigate.
              </div>

              {/* Performance Node Count Warning */}
              {totalNodesCount > 100 && (
                <div className="mb-3 px-3 py-2 bg-amber-950/20 border border-amber-900/40 text-amber-400 rounded flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-[10px]">
                  <span className="font-mono">
                    ⚠️ HIGH_NODE_COUNT: Graph contains {totalNodesCount} nodes. Performance might degrade.
                  </span>
                  {!simplifyGraph && (
                    <button
                      onClick={() => setSimplifyGraph(true)}
                      className="bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 border border-amber-500/40 px-2 py-0.5 rounded font-mono transition-colors text-[9px]"
                    >
                      ENABLE_SIMPLIFY
                    </button>
                  )}
                </div>
              )}

              {/* Visualizer Canvas Wrapper */}
              <div className="relative border border-neutral-850 bg-neutral-950 rounded flex-1 flex flex-col min-h-[460px] overflow-hidden">
                {/* SKELETON GRAPH: Render loaded placeholder patterns instead of simple spinners */}
                {graphLoading && (
                  <div className="absolute inset-0 bg-neutral-950/85 flex flex-col justify-between p-6 animate-pulse z-20">
                    <div className="flex justify-between items-center w-full">
                      <div className="h-4 bg-neutral-900 rounded w-1/4" />
                      <div className="h-4 bg-neutral-900 rounded w-12" />
                    </div>
                    <div className="flex-1 flex items-center justify-center">
                      <div className="w-36 h-36 rounded-full border border-neutral-900 flex items-center justify-center relative">
                        <div className="w-24 h-24 rounded-full border border-dashed border-neutral-900" />
                        <div className="w-12 h-12 rounded-full border border-neutral-900" />
                        <div className="absolute top-4 left-6 w-3 h-3 bg-neutral-900 rounded-full" />
                        <div className="absolute bottom-6 right-8 w-3.5 h-3.5 bg-neutral-900 rounded-full" />
                      </div>
                    </div>
                    <div className="h-6 bg-neutral-900 rounded w-1/3" />
                  </div>
                )}

                {graphError && (
                  <div className="absolute inset-0 bg-neutral-950 flex flex-col items-center justify-center p-6 text-center z-20 space-y-3">
                    <span className="text-red-500 font-bold text-xs uppercase tracking-wider">GRAPH_RENDER_FAILURE</span>
                    <p className="text-[11px] text-neutral-400 max-w-sm">{graphError}</p>
                  </div>
                )}

                {/* Empty State */}
                {!graphLoading && !graphError && cyElements.length === 0 && (
                  <div className="absolute inset-0 bg-neutral-950 flex flex-col items-center justify-center z-20">
                    <span className="text-neutral-500 text-xs font-mono">No nodes to render.</span>
                  </div>
                )}

                {/* Cytoscape DOM container */}
                <div ref={containerRef} className="absolute inset-0 w-full h-full cursor-grab active:cursor-grabbing" />

                {/* Zoom & Pan Overlay Toolbar */}
                <div className="absolute bottom-4 left-4 z-10 flex flex-col gap-1.5">
                  <button
                    onClick={() => cyRef.current?.zoom(cyRef.current.zoom() * 1.2)}
                    title="Zoom In"
                    className="w-7 h-7 bg-neutral-900 border border-neutral-800 text-neutral-400 hover:text-neutral-100 hover:border-neutral-700 flex items-center justify-center rounded font-bold text-xs transition-colors"
                  >
                    +
                  </button>
                  <button
                    onClick={() => cyRef.current?.zoom(cyRef.current.zoom() / 1.2)}
                    title="Zoom Out"
                    className="w-7 h-7 bg-neutral-900 border border-neutral-800 text-neutral-400 hover:text-neutral-100 hover:border-neutral-700 flex items-center justify-center rounded font-bold text-xs transition-colors"
                  >
                    -
                  </button>
                  <button
                    onClick={() => {
                      setSelectedNode(null);
                      if (cyRef.current) {
                        cyRef.current.reset();
                        cyRef.current.fit();
                        cyRef.current.elements().removeClass("dimmed highlighted");
                      }
                    }}
                    title="Reset View"
                    className="w-7 h-7 bg-neutral-900 border border-neutral-800 text-neutral-400 hover:text-neutral-100 hover:border-neutral-700 flex items-center justify-center rounded font-bold text-[9px] tracking-tighter transition-colors"
                  >
                    RST
                  </button>
                </div>

                {/* Edge tooltip overlay */}
                {hoveredEdge && (
                  <div className="absolute bottom-4 right-4 left-14 z-10 p-3 bg-neutral-900/95 border border-neutral-800 rounded font-mono text-[10px] text-neutral-300 flex flex-col gap-1 animate-fade-in backdrop-blur-md shadow-lg max-w-sm ml-auto">
                    <div className="flex justify-between items-center text-neutral-400 border-b border-neutral-800 pb-1 mb-1">
                      <span className="font-bold text-emerald-400 uppercase">TX_EDGE_INFO</span>
                      <span className="text-[9px]">{hoveredEdge.token} Transfer</span>
                    </div>
                    <div>
                      <span className="text-neutral-500">Value: </span>
                      <span className="font-bold text-neutral-200">{formatEthValue(hoveredEdge.value)}</span>
                    </div>
                    <div>
                      <span className="text-neutral-500">Time: </span>
                      <span>{formatTimestamp(hoveredEdge.timestamp)}</span>
                    </div>
                    <div className="flex items-center gap-1.5 pt-0.5">
                      <span className="text-neutral-500">Hash: </span>
                      <a
                        href={`https://etherscan.io/tx/${hoveredEdge.tx_hash}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-emerald-400 hover:text-emerald-300 hover:underline break-all"
                      >
                        {hoveredEdge.tx_hash.slice(0, 14)}...{hoveredEdge.tx_hash.slice(-10)} ↗
                      </a>
                    </div>
                  </div>
                )}

                {/* Selected Node Details side panel overlay inside graph wrapper */}
                {selectedNode && (
                  <div className="absolute top-0 right-0 h-full w-[310px] bg-neutral-950/95 border-l border-neutral-850 p-5 overflow-y-auto z-10 flex flex-col justify-between font-mono shadow-2xl transition-all animate-slide-in">
                    <div className="space-y-5">
                      <div className="flex justify-between items-center border-b border-neutral-900 pb-2">
                        <span className="text-xs font-bold text-emerald-400 uppercase tracking-widest">
                          WALLET_METRICS
                        </span>
                        <button
                          onClick={() => {
                            setSelectedNode(null);
                            if (cyRef.current) {
                              cyRef.current.elements().removeClass("dimmed highlighted");
                            }
                          }}
                          className="text-neutral-500 hover:text-neutral-300 text-[10px] font-bold px-1.5 py-0.5 bg-neutral-900 border border-neutral-800 rounded uppercase"
                        >
                          CLOSE
                        </button>
                      </div>

                      {/* Full Address */}
                      <div className="space-y-1">
                        <span className="text-[8px] text-neutral-500 uppercase tracking-wider block">FULL_ADDRESS:</span>
                        <div className="flex items-center justify-between gap-1 bg-neutral-900/60 p-2 border border-neutral-850 rounded">
                          <span className="text-[10px] text-neutral-300 break-all leading-normal select-all font-mono">
                            {selectedNode.address}
                          </span>
                          <button
                            onClick={() => handleCopy(selectedNode.address)}
                            className="text-[9px] text-neutral-400 hover:text-neutral-200 bg-neutral-950 px-1.5 py-0.5 rounded border border-neutral-800 font-bold tracking-tight"
                          >
                            {copiedAddress === selectedNode.address ? "COPIED" : "COPY"}
                          </button>
                        </div>
                      </div>

                      {/* Risk and Labels */}
                      <div className="grid grid-cols-2 gap-3">
                        <div className="p-2 border border-neutral-850 bg-neutral-900/10 rounded text-center">
                          <span className="text-[8px] text-neutral-500 block uppercase mb-0.5">RISK_SCORE</span>
                          <span className={`text-sm font-bold ${getRiskColor(selectedNode.risk_score).text}`}>
                            {selectedNode.risk_score}/100
                          </span>
                        </div>
                        <div className="p-2 border border-neutral-850 bg-neutral-900/10 rounded text-center overflow-hidden">
                          <span className="text-[8px] text-neutral-500 block uppercase mb-0.5">LABEL_TAG</span>
                          <span className="text-[9px] text-neutral-300 font-bold block truncate uppercase">
                            {selectedNode.label || selectedNode.entity_type || "UNKNOWN"}
                          </span>
                        </div>
                      </div>

                      {/* Risk Score Breakdown */}
                      <div className="space-y-2">
                        <span className="text-[8px] text-neutral-500 uppercase tracking-wider block">ANOMALY_RISK_BREAKDOWN:</span>
                        {walletFlaggedPatterns.length === 0 ? (
                          <div className="p-3 border border-neutral-900 bg-neutral-900/20 text-neutral-500 text-[10px] italic leading-relaxed rounded">
                            No active patterns flagged on this address. Adjacency Risk: {selectedNode.risk_score > 0 ? `${selectedNode.risk_score}% score via path proximity to mixers or sanctioned nodes.` : "0% clean."}
                          </div>
                        ) : (
                          <div className="space-y-2 max-h-[160px] overflow-y-auto pr-1">
                            {walletFlaggedPatterns.map((pat) => (
                              <div key={pat.id} className="p-2.5 border border-neutral-850 bg-neutral-900/30 rounded space-y-1">
                                <div className="flex justify-between items-center text-[9px] font-bold">
                                  <span className="text-neutral-300 uppercase truncate max-w-[130px]">{pat.pattern_type.replace(/_/g, " ")}</span>
                                  <span className={`px-1 py-0.5 border rounded-sm text-[8px] font-bold uppercase ${
                                    pat.severity >= 70 ? "text-red-400 bg-red-950/20 border-red-900/40" : 
                                    pat.severity >= 30 ? "text-amber-400 bg-amber-950/20 border-amber-900/40" : 
                                    "text-emerald-400 bg-emerald-950/20 border-emerald-900/40"
                                  }`}>
                                    SEV: {pat.severity}
                                  </span>
                                </div>
                                <p className="text-[9px] text-neutral-400 leading-normal font-sans">
                                  {pat.description}
                                </p>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>

                      {/* Timeline entries involving this address */}
                      {walletTimelineEvents.length > 0 && (
                        <div className="space-y-2 pt-2 border-t border-neutral-900">
                          <span className="text-[8px] text-neutral-500 uppercase tracking-wider block">TIMELINE_NARRATIVE:</span>
                          <div className="space-y-2 max-h-[120px] overflow-y-auto pr-1">
                            {walletTimelineEvents.map((evt, idx) => (
                              <div key={idx} className="p-2 border border-neutral-900 bg-neutral-950 rounded">
                                <span className="text-[8px] text-neutral-500 font-mono block mb-0.5">{evt.timestamp}</span>
                                <p className="text-[9px] text-neutral-400 font-sans leading-normal">
                                  {evt.event}
                                </p>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>

                    <div className="pt-4 border-t border-neutral-900 mt-4">
                      <button
                        onClick={() => {
                          setChatOpen(true);
                          handleSendChat(`Why is wallet ${selectedNode.address} flagged?`);
                        }}
                        className="w-full bg-emerald-500 hover:bg-emerald-400 text-neutral-950 font-bold text-[9px] py-2 rounded transition-all tracking-widest uppercase"
                      >
                        Ask Chat Agent about this wallet
                      </button>
                    </div>
                  </div>
                )}
              </div>

            </section>
          </div>

        </div>

      </main>

      {/* Floating Chat Assistant Panel Toggle Button (glowing badge) */}
      <button
        onClick={() => setChatOpen(true)}
        className="fixed bottom-6 right-6 z-40 bg-emerald-500 hover:bg-emerald-400 text-neutral-950 font-bold px-5 py-3 rounded-full flex items-center gap-2 shadow-2xl transition-all border border-emerald-400/50 hover:scale-105 active:scale-95 group font-mono text-xs uppercase animate-pulse"
      >
        <span className="relative flex h-2 w-2">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-neutral-950 opacity-75"></span>
          <span className="relative inline-flex rounded-full h-2 w-2 bg-neutral-950"></span>
        </span>
        Chat Agent
      </button>

      {/* Collapsible Chat Sidebar Panel scoped to current investigation */}
      {chatOpen && (
        <div className="fixed top-0 right-0 h-full w-[420px] max-w-full bg-neutral-950/98 border-l border-neutral-850 z-50 flex flex-col justify-between shadow-2xl font-mono animate-slide-in backdrop-blur-md">
          
          {/* Sidebar Header */}
          <div className="p-4 border-b border-neutral-900 bg-neutral-900/30 flex items-center justify-between">
            <div className="flex flex-col">
              <span className="text-xs font-bold text-emerald-400 uppercase tracking-widest">
                Compliance Chat Assistant
              </span>
              <span className="text-[8px] text-neutral-500 uppercase mt-0.5">
                Investigation Scope: {data?.id.slice(0, 8)}...
              </span>
            </div>
            <button
              onClick={() => setChatOpen(false)}
              className="text-xs text-neutral-400 hover:text-neutral-100 border border-neutral-850 bg-neutral-900/60 px-2.5 py-1 rounded transition-colors"
            >
              CLOSE
            </button>
          </div>

          {/* Messages Panel */}
          <div className="flex-1 p-5 overflow-y-auto space-y-4 text-[11px] leading-relaxed">
            <div className="text-neutral-500 italic font-sans">
              Consult with the AI compliance investigator about the timeline, suspicious transaction flows, or pattern specifics. Click any wallet address in the answers to highlight the node in the transaction graph layout.
            </div>

            {chatMessages.map((msg, idx) => (
              <div
                key={idx}
                className={`flex flex-col space-y-1 ${msg.role === "user" ? "items-end" : "items-start"}`}
              >
                <span className="text-[8px] text-neutral-500 uppercase tracking-widest">
                  {msg.role === "user" ? "OPERATOR" : "COMPLIANCE_AGENT"}
                </span>
                
                <div
                  className={`p-3 rounded max-w-[90%] whitespace-pre-wrap font-sans ${
                    msg.role === "user"
                      ? "bg-neutral-900 border border-neutral-850 text-neutral-200"
                      : "bg-neutral-900/40 border border-neutral-900 text-neutral-300"
                  }`}
                >
                  {parseMessageContent(msg.content)}
                </div>
              </div>
            ))}

            {isChatSending && (
              <div className="flex flex-col space-y-1 items-start">
                <span className="text-[8px] text-neutral-500 uppercase">COMPLIANCE_AGENT</span>
                <div className="p-3 rounded bg-neutral-900/20 border border-neutral-900 text-neutral-500 animate-pulse font-sans">
                  Analyzing metrics and compiling response...
                </div>
              </div>
            )}

            {chatError && (
              <div className="bg-red-500/10 border border-red-500/20 text-red-400 p-3 rounded">
                <span className="font-bold">AGENT ERROR:</span> {chatError}
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          {/* Quick Queries Suggestions */}
          <div className="px-4 py-2 bg-neutral-900/20 border-t border-neutral-900/40 flex flex-col gap-1.5">
            <span className="text-[8px] text-neutral-500 uppercase block tracking-wider mb-0.5">QUICK_QUERIES:</span>
            <div className="flex flex-wrap gap-1.5">
              <button
                onClick={() => handleSendChat(`Why is wallet ${data?.seed_address} flagged?`)}
                disabled={isChatSending}
                className="text-[9px] text-neutral-400 hover:text-neutral-200 bg-neutral-900 hover:bg-neutral-850 px-2 py-0.5 rounded transition-all border border-neutral-850 truncate max-w-[170px]"
              >
                "Why is wallet flagged?"
              </button>
              <button
                onClick={() => handleSendChat("Which wallet in this graph has the highest risk score and why?")}
                disabled={isChatSending}
                className="text-[9px] text-neutral-400 hover:text-neutral-200 bg-neutral-900 hover:bg-neutral-850 px-2 py-0.5 rounded transition-all border border-neutral-850"
              >
                "Highest risk wallet?"
              </button>
              <button
                onClick={() => handleSendChat("What's the total amount that moved through the transactions?")}
                disabled={isChatSending}
                className="text-[9px] text-neutral-400 hover:text-neutral-200 bg-neutral-900 hover:bg-neutral-850 px-2 py-0.5 rounded transition-all border border-neutral-850"
              >
                "Total volume moved?"
              </button>
            </div>
          </div>

          {/* Form Input Footer */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSendChat(chatInput);
            }}
            className="border-t border-neutral-900 bg-neutral-950 p-3 flex gap-2"
          >
            <div className="flex-1 bg-neutral-900 border border-neutral-850 focus-within:border-emerald-500/50 rounded flex items-center px-3 transition-all">
              <span className="text-emerald-500 text-[10px] mr-1.5 font-bold select-none">&gt;</span>
              <input
                type="text"
                placeholder="Ask compliance agent..."
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                disabled={isChatSending}
                className="flex-1 bg-transparent py-2.5 text-[10px] text-neutral-200 outline-none placeholder-neutral-700 font-mono"
              />
            </div>
            <button
              type="submit"
              disabled={isChatSending || !chatInput.trim()}
              className="bg-emerald-500 text-neutral-950 hover:bg-emerald-400 disabled:bg-neutral-900 disabled:text-neutral-700 font-bold text-[9px] px-4 py-2.5 rounded transition-all uppercase tracking-wider"
            >
              SEND
            </button>
          </form>

        </div>
      )}

      {/* Footer */}
      <footer className="border-t border-neutral-900 py-6 bg-neutral-950/50 text-center text-xs text-neutral-600 tracking-wider">
        CORE_FORENSICS_SYSTEM_LOCAL_SESSION | VER: 1.0.0
      </footer>
    </div>
  );
}
