import { describe, expect, it } from 'vitest';
import type { WFEdge, WFNode } from '../api/types';
import { applyCommand, type GraphCommand, type GraphSnapshot } from './commands';

const n1: WFNode = { id: 'n1', type: 'task.input', position: { x: 0, y: 0 }, config: { text: '' } };
const n2: WFNode = { id: 'n2', type: 'agent.requirement', position: { x: 10, y: 10 }, config: {} };
const n3: WFNode = { id: 'n3', type: 'agent.art', position: { x: 20, y: 20 }, config: {} };
const e1: WFEdge = { id: 'e1', source: 'n1', sourcePort: 'text', target: 'n2', targetPort: 'input' };
const e2: WFEdge = { id: 'e2', source: 'n2', sourcePort: 'spec', target: 'n3', targetPort: 'spec' };

function snapshot(nodes: WFNode[], edges: WFEdge[]): GraphSnapshot {
  return { nodes, edges };
}

function command(label: string, before: GraphSnapshot, after: GraphSnapshot): GraphCommand {
  return { label, before, after };
}

describe('applyCommand (before/after snapshots)', () => {
  it('returns after on redo and before on undo', () => {
    const before = snapshot([n1], []);
    const after = snapshot([n1, n2], []);
    const add = command('添加节点', before, after);

    expect(applyCommand(add, 1)).toBe(after);
    expect(applyCommand(add, -1)).toBe(before);
  });

  it('restores exact node order after deleting a middle node', () => {
    const before = snapshot([n1, n2, n3], [e1, e2]);
    const after = snapshot([n1, n3], []);
    const remove = command('删除节点', before, after);

    const undone = applyCommand(remove, -1);
    expect(undone).toBe(before);
    expect(undone.nodes.map((node) => node.id)).toEqual(['n1', 'n2', 'n3']);
    expect(undone.edges.map((edge) => edge.id)).toEqual(['e1', 'e2']);
  });

  it('restores exact edge order after deleting a middle edge', () => {
    const before = snapshot([n1, n2, n3], [e1, e2]);
    const after = snapshot([n1, n2, n3], [e2]);
    const disconnect = command('删除连线', before, after);

    const undone = applyCommand(disconnect, -1);
    expect(undone).toBe(before);
    expect(undone.edges.map((edge) => edge.id)).toEqual(['e1', 'e2']);
  });

  it('restores the original snapshot after config and position changes', () => {
    const before = snapshot([n2], []);
    const configAfter = snapshot([{ ...n2, config: { prompt: 'hello' } }], []);
    const moveAfter = snapshot([{ ...n2, position: { x: 100, y: 50 } }], []);

    expect(applyCommand(command('改配置', before, configAfter), -1)).toBe(before);
    expect(applyCommand(command('移动节点', before, moveAfter), -1)).toBe(before);
  });
});
