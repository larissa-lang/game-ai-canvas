import type { AgentResponse } from '../api/types';
import type { GraphSnapshot } from '../graph/commands';

export function agentSnapshotIfCurrent(
  result: AgentResponse,
  requestRevision: number,
  currentRevision: number,
): GraphSnapshot | null {
  if (requestRevision !== currentRevision) return null;
  if (!result.ops || result.ops.length === 0) return null;
  return { nodes: result.nodes, edges: result.edges };
}
