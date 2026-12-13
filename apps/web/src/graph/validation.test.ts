import { describe, expect, it } from 'vitest';
import type { NodeSpec, WFEdge, WFNode } from '../api/types';
import { canConnect, wouldCreateCycle } from './validation';

const specs = new Map<string, NodeSpec>([
  [
    'agent.requirement',
    {
      type: 'agent.requirement',
      title: '需求分析',
      category: 'agent',
      inputs: [{ name: 'input', type: 'text', required: true }],
      outputs: [{ name: 'spec', type: 'json' }],
      configSchema: {},
      defaultConfig: {},
    },
  ],
  [
    'agent.art',
    {
      type: 'agent.art',
      title: '美术',
      category: 'agent',
      inputs: [{ name: 'spec', type: 'json', required: true }],
      outputs: [
        { name: 'image', type: 'image' },
        { name: 'asset_manifest', type: 'json' },
      ],
      configSchema: {},
      defaultConfig: {},
    },
  ],
  [
    'agent.code',
    {
      type: 'agent.code',
      title: '代码',
      category: 'agent',
      inputs: [
        { name: 'spec', type: 'json', required: true },
        { name: 'asset_manifest', type: 'json', required: true },
      ],
      outputs: [{ name: 'code', type: 'code' }],
      configSchema: {},
      defaultConfig: {},
    },
  ],
]);

function node(id: string, type: string): WFNode {
  return { id, type, position: { x: 0, y: 0 }, config: {} };
}

function edge(id: string, source: string, sourcePort: string, target: string, targetPort: string): WFEdge {
  return { id, source, sourcePort, target, targetPort };
}

describe('canConnect', () => {
  it('allows same-type ports', () => {
    const nodes = [node('r', 'agent.requirement'), node('a', 'agent.art')];
    const result = canConnect(nodes, [], specs, {
      source: 'r',
      sourcePort: 'spec',
      target: 'a',
      targetPort: 'spec',
    });
    expect(result.ok).toBe(true);
  });

  it('rejects missing source or target node', () => {
    const nodes = [node('a', 'agent.art')];
    const result = canConnect(nodes, [], specs, {
      source: 'missing',
      sourcePort: 'image',
      target: 'a',
      targetPort: 'spec',
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe('E_BAD_REF');
  });

  it('rejects unregistered node type', () => {
    const nodes = [node('x', 'agent.unknown'), node('a', 'agent.art')];
    const result = canConnect(nodes, [], specs, {
      source: 'x',
      sourcePort: 'out',
      target: 'a',
      targetPort: 'spec',
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe('E_UNKNOWN_TYPE');
  });

  it('rejects a port that does not exist', () => {
    const nodes = [node('r', 'agent.requirement'), node('a', 'agent.art')];
    const result = canConnect(nodes, [], specs, {
      source: 'r',
      sourcePort: 'missing',
      target: 'a',
      targetPort: 'spec',
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe('E_PORT_MISMATCH');
  });

  it('rejects type mismatch', () => {
    const nodes = [node('a', 'agent.art'), node('c', 'agent.code')];
    const result = canConnect(nodes, [], specs, {
      source: 'a',
      sourcePort: 'image',
      target: 'c',
      targetPort: 'spec',
    });
    expect(result).toEqual({ ok: false, code: 'E_PORT_MISMATCH', message: expect.any(String) });
  });

  it('rejects occupied input', () => {
    const nodes = [node('r', 'agent.requirement'), node('a', 'agent.art')];
    const edges = [edge('e1', 'r', 'spec', 'a', 'spec')];
    const result = canConnect(nodes, edges, specs, {
      source: 'r',
      sourcePort: 'spec',
      target: 'a',
      targetPort: 'spec',
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe('E_PORT_OCCUPIED');
  });

  it('rejects cycle', () => {
    const nodes = [node('a1', 'agent.art'), node('a2', 'agent.art')];
    const edges = [edge('e1', 'a1', 'asset_manifest', 'a2', 'spec')];
    const result = canConnect(nodes, edges, specs, {
      source: 'a2',
      sourcePort: 'asset_manifest',
      target: 'a1',
      targetPort: 'spec',
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe('E_CYCLE');
  });

  it('rejects self loop', () => {
    const nodes = [node('a', 'agent.art')];
    const result = canConnect(nodes, [], specs, {
      source: 'a',
      sourcePort: 'asset_manifest',
      target: 'a',
      targetPort: 'spec',
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe('E_CYCLE');
  });
});

describe('wouldCreateCycle', () => {
  it('detects reachability back to source', () => {
    const edges = [edge('e1', 'a', 'out', 'b', 'in')];
    expect(wouldCreateCycle(edges, 'b', 'a')).toBe(true);
    expect(wouldCreateCycle(edges, 'a', 'b')).toBe(false);
  });
});
