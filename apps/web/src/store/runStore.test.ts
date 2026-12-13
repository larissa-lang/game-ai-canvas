import { beforeEach, describe, expect, it } from 'vitest';
import { applyRunEvent, emptyRunState, useRunStore } from './runStore';
import type { NodeRun, RunDetail, RunEvent } from '../api/types';

function event(
  type: string,
  data: Record<string, unknown>,
  seq = 1,
  nodeId?: string,
): RunEvent {
  return {
    runId: 'r1',
    nodeId: nodeId ?? null,
    attempt: nodeId ? 1 : null,
    seq,
    ts: '2026-12-13T00:00:00Z',
    type,
    data,
  };
}

function nodeRun(nodeId: string, attempt: number, status: NodeRun['status']): NodeRun {
  return {
    id: `n-${attempt}`,
    runId: 'r1',
    nodeId,
    attempt,
    status,
    input: {},
    output: {},
    logs: [],
    error: null,
    tokens: 0,
    cost: 0,
    startedAt: null,
    endedAt: null,
  };
}

beforeEach(() => {
  useRunStore.getState().resetRun();
});

describe('applyRunEvent', () => {
  it('applies node lifecycle events', () => {
    let state = emptyRunState();
    state = applyRunEvent(state, event('run_started', { status: 'running' }));
    state = applyRunEvent(state, event('node_started', { status: 'running' }, 2, 'n1'));
    state = applyRunEvent(
      state,
      event('node_succeeded', { output: { code: 'x=1' }, tokens: 5, cost: 0.1 }, 3, 'n1'),
    );
    state = applyRunEvent(state, event('run_finished', { status: 'success' }, 4));

    expect(state.status).toBe('success');
    expect(state.nodeRuns.n1.status).toBe('success');
    expect(state.nodeRuns.n1.output).toEqual({ code: 'x=1' });
    expect(state.nodeRuns.n1.tokens).toBe(5);
    expect(state.nodeRuns.n1.cost).toBe(0.1);
    expect(state.nodeRuns.n1.endedAt).toBe('2026-12-13T00:00:00Z');
  });

  it('ignores duplicate seq events', () => {
    let state = emptyRunState();
    const log = event('node_log', { level: 'info', message: 'hello' }, 1, 'n1');
    state = applyRunEvent(state, log);
    state = applyRunEvent(state, log);
    expect(state.logs).toHaveLength(1);
  });

  it('collects node logs', () => {
    let state = emptyRunState();
    state = applyRunEvent(
      state,
      event('node_log', { level: 'warn', message: 'retry' }, 1, 'n1'),
    );
    expect(state.logs).toEqual([
      {
        seq: 1,
        nodeId: 'n1',
        attempt: 1,
        level: 'warn',
        message: 'retry',
        ts: '2026-12-13T00:00:00Z',
      },
    ]);
  });

  it('records node failures', () => {
    let state = emptyRunState();
    state = applyRunEvent(
      state,
      event('node_failed', { error: { message: 'boom', reasons: [] } }, 1, 'n1'),
    );
    expect(state.nodeRuns.n1.status).toBe('failed');
    expect(state.nodeRuns.n1.error).toEqual({ message: 'boom', reasons: [] });
  });

  it('marks skipped nodes', () => {
    let state = emptyRunState();
    state = applyRunEvent(
      state,
      event('node_skipped', { reason: '上游失败或跳过' }, 1, 'n2'),
    );
    expect(state.nodeRuns.n2.status).toBe('skipped');
    expect(state.nodeRuns.n2.endedAt).toBe('2026-12-13T00:00:00Z');
  });
});

describe('useRunStore.setRunDetail', () => {
  it('keeps the latest attempt per node and sorts logs by seq', () => {
    const detail: RunDetail = {
      id: 'r1',
      workflowId: 'w1',
      status: 'success',
      llmMode: 'mock',
      faults: [],
      startedAt: null,
      endedAt: null,
      nodeRuns: [
        {
          ...nodeRun('n1', 1, 'failed'),
          logs: [{ seq: 4, level: 'info', message: 'second', ts: 't2' }],
        },
        {
          ...nodeRun('n1', 2, 'success'),
          logs: [{ seq: 2, level: 'info', message: 'first', ts: 't1' }],
        },
      ],
      lastEventSeq: 5,
    };

    useRunStore.getState().setRunDetail(detail);
    const state = useRunStore.getState();

    expect(state.runId).toBe('r1');
    expect(state.nodeRuns.n1.attempt).toBe(2);
    expect(state.nodeRuns.n1.status).toBe('success');
    expect(state.logs.map((log) => log.message)).toEqual(['first', 'second']);
    expect(state.lastSeq).toBe(5);
  });
});
