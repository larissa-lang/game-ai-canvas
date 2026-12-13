import { create } from 'zustand';
import type { NodeRun, NodeStatus, RunDetail, RunEvent, RunStatus, RunSummary } from '../api/types';

export interface RunLogEntry {
  seq: number;
  nodeId: string | null;
  attempt: number | null;
  level: string;
  message: string;
  ts: string;
}

export interface RunData {
  runId: string | null;
  status: RunStatus | null;
  llmMode: string | null;
  nodeRuns: Record<string, NodeRun>;
  logs: RunLogEntry[];
  lastSeq: number;
  reconnectNonce: number;
  error: string | null;
}

export interface RunState extends RunData {
  start: (run: RunSummary) => void;
  setRunDetail: (detail: RunDetail) => void;
  applyEvent: (event: RunEvent) => void;
  setError: (error: string | null) => void;
  resetRun: () => void;
}

function latestByNode(nodeRuns: NodeRun[]): Record<string, NodeRun> {
  const result: Record<string, NodeRun> = {};
  for (const nodeRun of nodeRuns) {
    const current = result[nodeRun.nodeId];
    if (!current || nodeRun.attempt > current.attempt) {
      result[nodeRun.nodeId] = nodeRun;
    }
  }
  return result;
}

export function emptyRunState(): RunData {
  return {
    runId: null,
    status: null,
    llmMode: null,
    nodeRuns: {},
    logs: [],
    lastSeq: 0,
    reconnectNonce: 0,
    error: null,
  };
}

export function applyRunEvent(state: RunData, event: RunEvent): RunData {
  // StrictMode 双订阅 / EventSource 重连可能重复投递；按 seq 幂等去重。
  if (event.seq <= state.lastSeq) return state;

  const data = event.data ?? {};
  const next: Partial<RunData> = { lastSeq: event.seq };
  if (event.type === 'run_started') next.status = 'running';
  if (event.type === 'run_finished') {
    next.status = String(data.status ?? 'failed') as RunStatus;
  }
  if (event.nodeId) {
    const existing = state.nodeRuns[event.nodeId];
    const base: NodeRun = existing ?? {
      id: `${event.runId}:${event.nodeId}:${event.attempt ?? 1}`,
      runId: event.runId,
      nodeId: event.nodeId,
      attempt: event.attempt ?? 1,
      status: 'pending',
      input: {},
      output: {},
      logs: [],
      error: null,
      tokens: 0,
      cost: 0,
      startedAt: null,
      endedAt: null,
    };
    const statusByType: Record<string, NodeStatus> = {
      node_queued: 'queued',
      node_started: 'running',
      node_succeeded: 'success',
      node_failed: 'failed',
      node_skipped: 'skipped',
    };
    next.nodeRuns = {
      ...state.nodeRuns,
      [event.nodeId]: {
        ...base,
        attempt: event.attempt ?? base.attempt,
        status: statusByType[event.type] ?? base.status,
        output:
          event.type === 'node_succeeded'
            ? (data.output as Record<string, unknown>)
            : base.output,
        error:
          event.type === 'node_failed'
            ? (data.error as Record<string, unknown>)
            : event.type === 'node_queued' || event.type === 'node_started'
              ? null
              : base.error,
        tokens: Number(data.tokens ?? base.tokens),
        cost: Number(data.cost ?? base.cost),
        startedAt:
          event.type === 'node_started'
            ? event.ts
            : event.type === 'node_queued'
              ? null
              : base.startedAt,
        endedAt:
          event.type === 'node_succeeded' ||
          event.type === 'node_failed' ||
          event.type === 'node_skipped'
            ? event.ts
            : event.type === 'node_queued' || event.type === 'node_started'
              ? null
              : base.endedAt,
      },
    };
  }
  if (
    event.type === 'node_log' &&
    !state.logs.some((log) => log.seq === event.seq)
  ) {
    next.logs = [
      ...state.logs,
      {
        seq: event.seq,
        nodeId: event.nodeId ?? null,
        attempt: event.attempt ?? null,
        level: String(data.level ?? 'info'),
        message: String(data.message ?? ''),
        ts: event.ts,
      },
    ];
  }
  return { ...state, ...next };
}

export const useRunStore = create<RunState>((set) => ({
  ...emptyRunState(),

  start: (run) =>
    set((state) => {
      const sameRun = state.runId === run.id;
      return {
        runId: run.id,
        status: run.status,
        llmMode: run.llmMode ?? null,
        nodeRuns: sameRun ? state.nodeRuns : {},
        logs: sameRun ? state.logs : [],
        lastSeq: sameRun ? state.lastSeq : 0,
        reconnectNonce: state.reconnectNonce + 1,
        error: null,
      };
    }),

  setRunDetail: (detail) =>
    set((state) => ({
      runId: detail.id,
      status: detail.status,
      llmMode: detail.llmMode ?? null,
      nodeRuns: latestByNode(detail.nodeRuns ?? []),
      logs: (detail.nodeRuns ?? [])
        .flatMap((nodeRun) =>
          (nodeRun.logs ?? []).map((log) => ({
            seq: Number(log.seq ?? 0),
            nodeId: nodeRun.nodeId,
            attempt: nodeRun.attempt,
            level: String(log.level ?? 'info'),
            message: String(log.message ?? ''),
            ts: String(log.ts ?? ''),
          })),
        )
        .sort((a, b) => a.seq - b.seq),
      lastSeq: detail.lastEventSeq ?? 0,
      reconnectNonce: state.reconnectNonce + 1,
      error: null,
    })),

  applyEvent: (event) => set((state) => applyRunEvent(state, event)),

  setError: (error) => set({ error }),

  resetRun: () => set(emptyRunState()),
}));
