# On-Chain Forensic AML Detection Methodology

This document details the anti-money laundering (AML) detection heuristics, risk-scoring architecture, and network analysis methodology utilized by the **On-Chain Forensics Agent**.

---

## 1. Overview of AML Stages on public Blockchains

Money laundering typically operates in three core stages. Blockchain forensics maps transaction graphs to these phases:

```
[ Placement ] ──> Move illicit cash/tokens to the blockchain (or switch addresses).
[ Layering  ] ──> Execute complex transfers (peel chains, split hops, mixers) to obscure origin.
[ Integration] ──> Reconsolidate funds into exchanges/OTC desks to cash out to fiat.
```

The system employs five targeted algorithmic heuristic detectors to capture transaction profiles matching these activities.

---

## 2. The 5 Pattern Detectors

### I. Structuring (Smurfing)
- **Heuristic**: Scans for a single sender splitting a large value into multiple smaller outbound transfers (each within a close value tolerance, e.g., $\pm 5\%$, and below a threshold, typically $10$ ETH equivalent) targeting different recipient addresses within a brief time window.
- **Real-World Typology**: **Smurfing / Structuring**. Approximates bank structuring under the Bank Secrecy Act (BSA) where cash deposits are kept below $10,000 USD to avoid automatic Currency Transaction Report (CTR) filings. On-chain, this is used to bypass exchange compliance thresholds or automated transaction monitoring systems (TMS).
- **Default Severity**: **60 / 100**. Indicates deliberate obfuscation behavior.

### II. Peel Chain
- **Heuristic**: Detects a linear sequence of transactions ($Hops \ge 3$) where a starting address sends funds to a recipient, which immediately peels off a portion (often to an exchange, mixer, or cashout address) and forwards the remaining balance to a newly generated change address, repeating this pattern recursively.
- **Real-World Typology**: **Peel Chains**. A classic layering technique used to wash funds stolen in ransomware attacks, exchange hacks, and darknet market sales. By continuously generating fresh change addresses, the laundered assets are scattered, making manual tracing extremely labor-intensive.
- **Default Severity**: **75 / 100**. Represents highly suspicious automated layering behavior.

### III. Fan-Out & Fan-In (Layering & Integration)
- **Heuristic**:
  - **Fan-Out**: Identifies a node distributing funds to a high number of outbound addresses (high out-degree, e.g., $\ge 4$).
  - **Fan-In**: Identifies a node consolidating funds from a high number of inbound addresses (high in-degree, e.g., $\ge 4$).
- **Real-World Typology**: **Dispersion (Layering) and Consolidation (Integration)**.
  - *Fan-out* disperses funds across a network of "mule" wallets to break the audit trail.
  - *Fan-in* acts as a collector node before transferring the combined proceeds to a centralized gateway (like a fiat off-ramp or OTC desk).
- **Default Severity**: **50 / 100**. While common in commercial payrolls or pool distribution, it represents high risk when connected to illicit seed addresses.

### IV. Mixer Contact
- **Heuristic**: Traverses the transaction graph using a Breadth-First Search (BFS) starting at the seed address (up to $2$ hops) to identify direct links or close proximity transactions involving known mixers (e.g., Tornado Cash, Railgun) or sanctioned wallet clusters (sourced from OFAC lists).
- **Real-World Typology**: **Sanction Evasion & Privacy Shield Placement**. Direct interaction with mixers breaks the historical transaction chain. Interaction with sanctioned addresses constitutes a direct violation of regulatory requirements (e.g., OFAC compliance).
- **Default Severity**: **95 / 100** (Direct contact) | **80 / 100** (Indirect/Hop-2 proximity).

### V. High-Velocity Flow
- **Heuristic**: Analyzes transactions occurring in rapid succession (e.g., time difference $\le 10$ minutes) between a chain of consecutive hops.
- **Real-World Typology**: **Algorithmic Laundering / Botnets**. Indicates script-driven automated layering designed to quickly wash funds before centralized exchanges can trigger freezes or blacklist the addresses.
- **Default Severity**: **40 / 100**. High velocity combined with other patterns significantly elevates the overall confidence of automated money laundering.

---

## 3. Mathematical Risk-Scoring Formula

Instead of a simple average, which suffers from **risk dilution** (where a single critical flag like *Mixer Contact* is watered down by low-severity flags), we employ a custom **diminishing returns compounding formula**:

$$\text{Risk Score} = S_{\text{max}} + (100 - S_{\text{max}}) \times \left( 0.25 \times \frac{S_{\text{second}}}{100} + 0.10 \times \frac{\sum S_{\text{others}}}{100} \right)$$

Where:
- $S_{\text{max}}$ is the highest severity score among all flagged patterns on the wallet.
- $S_{\text{second}}$ is the second-highest severity score.
- $\sum S_{\text{others}}$ is the sum of all remaining pattern severity scores.

### Why this design?
1. **Establishes a Floor**: The most severe alert determines the minimum base risk. If a wallet interacts directly with an OFAC-sanctioned mixer, the base risk is automatically set to at least $95\%$.
2. **Compounding Indicators**: Additional pattern detections increase the final risk score, capturing the compound nature of multi-layered laundering.
3. **Diminishing Returns**: As the risk score approaches $100\%$, each subsequent alert has a smaller marginal effect.
4. **Capped Limit**: The final score is mathematically bounded between $[0, 100]$ using a `min(100.0, score)` clamp.

---

## 4. Interview talking points (Resume Guide)

When discussing this system in technical interviews, focus on the following engineering and domain challenges:

*   **Directed Multigraph Challenge**: On-chain transfers are directed multigraphs (multiple parallel transactions between the same sender and receiver). Traditional graph engines fail to represent parallel bezier curves nicely. We chose Cytoscape.js over simple force-directed engines to support parallel edges, custom node geometry, and high-performance filtering.
*   **BFS Scale & Truncation**: Crawling complete transaction histories of active wallets can lead to exponential scale issues (the "supernode" problem, e.g., exchange wallets). We capped the BFS at a depth limit of $2$ and maximum node expansion count of $200$, filtering out low-risk leaf nodes to maintain 60fps rendering speeds.
*   **Agentic Report Generation vs. Single-Shot LLMs**: Generating compliance reports requires structured data retrieval (involved wallets, flagged patterns, transaction histories). A single-shot LLM prompt is prone to hallucinations and context limit exhaustion. By utilizing a ReAct agent, the AI can selectively call tools like `get_flagged_patterns` or `get_wallet_history`, dynamically structuring its reasoning step-by-step.
