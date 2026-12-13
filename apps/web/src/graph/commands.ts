import type { WFEdge, WFNode } from '../api/types';

export interface GraphSnapshot {
  nodes: WFNode[];
  edges: WFEdge[];
}

export interface XY {
  x: number;
  y: number;
}

export interface GraphCommand {
  label: string;
  before: GraphSnapshot;
  after: GraphSnapshot;
}

export function applyCommand(command: GraphCommand, direction: 1 | -1): GraphSnapshot {
  return direction === 1 ? command.after : command.before;
}
