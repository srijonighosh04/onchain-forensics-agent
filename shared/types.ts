/**
 * Shared Type Definitions for On-Chain Forensics Agent
 */

export interface HealthCheckResponse {
  status: string;
  environment: string;
}

export interface AddressAnalysisRequest {
  address: string;
  depth?: number;
  network?: 'ethereum' | 'sepolia' | 'mainnet';
}

export interface TransactionTrace {
  hash: string;
  from: string;
  to: string;
  value: string;
  timestamp: string;
  gasUsed: string;
  isSuspicious: boolean;
  alertReason?: string;
}

export interface AddressAnalysisResult {
  address: string;
  riskScore: number; // 0 to 100
  label?: string; // e.g. "Tornado Cash User", "Exchange Hot Wallet"
  tracedTransactions: TransactionTrace[];
  summary: string;
}
