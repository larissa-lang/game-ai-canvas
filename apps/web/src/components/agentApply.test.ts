import { describe, expect, it } from 'vitest';
import type { AgentResponse } from '../api/types';
import { agentSnapshotIfCurrent } from './agentApply';

const result: AgentResponse = {
  message: '已添加性能 Agent',
  ops: [{ op: 'add_node', nodeType: 'agent.perf' }],
  nodes: [],
  edges: [],
  attempts: 1,
  version: 1,
};

describe('agentSnapshotIfCurrent', () => {
  it('applies only when revision is unchanged', () => {
    expect(agentSnapshotIfCurrent(result, 3, 3)).toEqual({
      nodes: [],
      edges: [],
    });
  });

  it('rejects a result when the canvas changed during the request', () => {
    expect(agentSnapshotIfCurrent(result, 3, 4)).toBeNull();
  });

  it('returns null for an empty op batch', () => {
    expect(
      agentSnapshotIfCurrent({ ...result, ops: [] }, 3, 3),
    ).toBeNull();
  });
});
