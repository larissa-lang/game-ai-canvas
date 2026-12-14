import { beforeEach, describe, expect, it } from 'vitest';
import type { NodeSpec, WFEdge, WFNode } from '../api/types';
import { useWorkflowStore } from './workflowStore';

const n1: WFNode = { id: 'n1', type: 'task.input', position: { x: 0, y: 0 }, config: { text: '' } };
const n2: WFNode = { id: 'n2', type: 'agent.requirement', position: { x: 10, y: 10 }, config: {} };
const n3: WFNode = { id: 'n3', type: 'agent.art', position: { x: 20, y: 20 }, config: {} };
const art1: WFNode = { id: 'art1', type: 'agent.art', position: { x: 30, y: 30 }, config: {} };
const art2: WFNode = { id: 'art2', type: 'agent.art', position: { x: 40, y: 40 }, config: {} };
const e1: WFEdge = { id: 'e1', source: 'n1', sourcePort: 'text', target: 'n2', targetPort: 'input' };
const e2: WFEdge = { id: 'e2', source: 'n2', sourcePort: 'spec', target: 'n3', targetPort: 'spec' };

const requirementSpec: NodeSpec = {
  type: 'agent.requirement',
  title: '需求分析',
  category: 'agent',
  inputs: [{ name: 'input', type: 'text', required: true }],
  outputs: [{ name: 'spec', type: 'json' }],
  configSchema: {},
  defaultConfig: {},
};

const artSpec: NodeSpec = {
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
};

beforeEach(() => {
  useWorkflowStore.getState().setSpecs([requirementSpec, artSpec]);
  useWorkflowStore.getState().setGraph(
    { nodes: [n1, n2, n3], edges: [e1, e2] },
    { workflowId: 'w1', name: '测试工作流', version: 1 },
  );
});

describe('workflowStore snapshots and revision', () => {
  it('undo restores exact node and edge order after deleting a node', () => {
    useWorkflowStore.getState().removeNode('n2');
    expect(useWorkflowStore.getState().nodes.map((node) => node.id)).toEqual(['n1', 'n3']);

    useWorkflowStore.getState().undo();

    expect(useWorkflowStore.getState().nodes.map((node) => node.id)).toEqual(['n1', 'n2', 'n3']);
    expect(useWorkflowStore.getState().edges.map((edge) => edge.id)).toEqual(['e1', 'e2']);
  });

  it('increments revision on graph changes and undo/redo', () => {
    const base = useWorkflowStore.getState().revision;
    useWorkflowStore.getState().removeNode('n2');
    expect(useWorkflowStore.getState().revision).toBe(base + 1);

    useWorkflowStore.getState().undo();
    expect(useWorkflowStore.getState().revision).toBe(base + 2);

    useWorkflowStore.getState().redo();
    expect(useWorkflowStore.getState().revision).toBe(base + 3);
  });

  it('increments revision only when the name actually changes', () => {
    const base = useWorkflowStore.getState().revision;
    useWorkflowStore.getState().renameWorkflow('新名字');
    expect(useWorkflowStore.getState().revision).toBe(base + 1);

    useWorkflowStore.getState().renameWorkflow('新名字');
    expect(useWorkflowStore.getState().revision).toBe(base + 1);
  });

  it('resets revision and dirty when loading a graph', () => {
    useWorkflowStore.getState().renameWorkflow('改过');
    expect(useWorkflowStore.getState().dirty).toBe(true);

    useWorkflowStore.getState().setGraph(
      { nodes: [n1], edges: [] },
      { workflowId: 'w2', name: '已加载', version: 3 },
    );
    expect(useWorkflowStore.getState().revision).toBe(0);
    expect(useWorkflowStore.getState().dirty).toBe(false);
  });

  it('commits a drag move once and undo restores position', () => {
    useWorkflowStore.getState().setNodePosition('n2', { x: 100, y: 50 });
    useWorkflowStore.getState().commitMove('n2', { x: 10, y: 10 }, { x: 100, y: 50 });

    expect(useWorkflowStore.getState().nodes.find((node) => node.id === 'n2')?.position).toEqual({
      x: 100,
      y: 50,
    });
    expect(useWorkflowStore.getState().past).toHaveLength(1);

    useWorkflowStore.getState().undo();
    expect(useWorkflowStore.getState().nodes.find((node) => node.id === 'n2')?.position).toEqual({
      x: 10,
      y: 10,
    });
  });

  it('does not dirty a drag that returns to the original position', () => {
    useWorkflowStore.getState().setNodePosition('n2', { x: 100, y: 50 });
    useWorkflowStore.getState().setNodePosition('n2', { x: 10, y: 10 });
    useWorkflowStore.getState().commitMove('n2', { x: 10, y: 10 }, { x: 10, y: 10 });

    expect(useWorkflowStore.getState().dirty).toBe(false);
    expect(useWorkflowStore.getState().past).toHaveLength(0);
  });

  it('does not dirty transient position updates', () => {
    useWorkflowStore.getState().setNodePosition('n2', { x: 100, y: 50 });

    expect(useWorkflowStore.getState().dirty).toBe(false);
    expect(useWorkflowStore.getState().revision).toBe(0);
  });

  it('connect adds an edge and rejects an occupied input', () => {
    useWorkflowStore.getState().setGraph(
      { nodes: [n2, n3], edges: [] },
      { workflowId: 'w2', name: '连接测试', version: 1 },
    );

    const connected = useWorkflowStore.getState().connect({
      source: 'n2',
      sourcePort: 'spec',
      target: 'n3',
      targetPort: 'spec',
    });
    expect(connected).toEqual({ ok: true });
    expect(useWorkflowStore.getState().edges).toHaveLength(1);
    expect(useWorkflowStore.getState().past).toHaveLength(1);

    const duplicate = useWorkflowStore.getState().connect({
      source: 'n2',
      sourcePort: 'spec',
      target: 'n3',
      targetPort: 'spec',
    });
    expect(duplicate.ok).toBe(false);
    if (!duplicate.ok) expect(duplicate.code).toBe('E_PORT_OCCUPIED');
    expect(useWorkflowStore.getState().edges).toHaveLength(1);
  });

  it('connect rejects a cycle', () => {
    const cycleEdge: WFEdge = {
      id: 'cycle',
      source: 'art1',
      sourcePort: 'asset_manifest',
      target: 'art2',
      targetPort: 'spec',
    };
    useWorkflowStore.getState().setGraph(
      { nodes: [art1, art2], edges: [cycleEdge] },
      { workflowId: 'w2', name: '环路测试', version: 1 },
    );

    const result = useWorkflowStore.getState().connect({
      source: 'art2',
      sourcePort: 'asset_manifest',
      target: 'art1',
      targetPort: 'spec',
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe('E_CYCLE');
    expect(useWorkflowStore.getState().edges).toHaveLength(1);
  });

  it('clears redo history after a new graph edit', () => {
    useWorkflowStore.getState().removeNode('n2');
    useWorkflowStore.getState().undo();
    expect(useWorkflowStore.getState().future).toHaveLength(1);

    useWorkflowStore.getState().removeNode('n3');
    expect(useWorkflowStore.getState().future).toHaveLength(0);
  });

  it('clears node selection when the selected node is removed', () => {
    useWorkflowStore.getState().selectNode('n2');
    useWorkflowStore.getState().removeNode('n2');

    expect(useWorkflowStore.getState().selectedNodeId).toBeNull();
  });

  it('clears edge selection when the selected edge is disconnected', () => {
    useWorkflowStore.getState().selectEdge('e1');
    useWorkflowStore.getState().disconnect('e1');

    expect(useWorkflowStore.getState().selectedEdgeId).toBeNull();
  });

  it('addNode selects the new node and clears edge selection', () => {
    useWorkflowStore.getState().selectEdge('e1');
    useWorkflowStore.getState().addNode('agent.requirement');

    const state = useWorkflowStore.getState();
    expect(state.nodes).toHaveLength(4);
    expect(state.selectedNodeId).not.toBeNull();
    expect(state.selectedEdgeId).toBeNull();
    expect(state.past).toHaveLength(1);
  });

  it('deleteSelection removes the selected edge and undo restores it', () => {
    useWorkflowStore.getState().selectEdge('e1');
    useWorkflowStore.getState().deleteSelection();

    expect(useWorkflowStore.getState().edges.map((edge) => edge.id)).toEqual(['e2']);
    expect(useWorkflowStore.getState().selectedEdgeId).toBeNull();

    useWorkflowStore.getState().undo();
    expect(useWorkflowStore.getState().edges.map((edge) => edge.id)).toEqual(['e1', 'e2']);
  });

  it('deleteSelection removes the selected node and its incident edges', () => {
    useWorkflowStore.getState().selectNode('n2');
    useWorkflowStore.getState().deleteSelection();

    expect(useWorkflowStore.getState().nodes.map((node) => node.id)).toEqual(['n1', 'n3']);
    expect(useWorkflowStore.getState().edges).toEqual([]);
    expect(useWorkflowStore.getState().selectedNodeId).toBeNull();

    useWorkflowStore.getState().undo();
    expect(useWorkflowStore.getState().nodes.map((node) => node.id)).toEqual(['n1', 'n2', 'n3']);
    expect(useWorkflowStore.getState().edges.map((edge) => edge.id)).toEqual(['e1', 'e2']);
  });
});

describe('applySaveResult', () => {
  it('clears dirty when revision is unchanged', () => {
    const store = useWorkflowStore.getState();
    store.setSaving(true);
    const revisionAtSave = store.revision;

    store.applySaveResult({ id: 'w1', name: '服务端名字', version: 2 }, revisionAtSave);

    const after = useWorkflowStore.getState();
    expect(after.dirty).toBe(false);
    expect(after.name).toBe('服务端名字');
    expect(after.version).toBe(2);
    expect(after.saving).toBe(false);
  });

  it('keeps dirty and the current name when the graph changes during save', () => {
    const store = useWorkflowStore.getState();
    store.setSaving(true);
    const revisionAtSave = store.revision;
    store.renameWorkflow('保存期间改名');

    store.applySaveResult({ id: 'w1', name: '旧名字', version: 2 }, revisionAtSave);

    const after = useWorkflowStore.getState();
    expect(after.dirty).toBe(true);
    expect(after.name).toBe('保存期间改名');
    expect(after.version).toBe(2);
    expect(after.saving).toBe(false);
  });
});

describe('agent transaction', () => {
  it('applies an agent result as one undoable transaction', () => {
    const codeNode: WFNode = {
      id: 'code',
      type: 'agent.code',
      position: { x: 300, y: 0 },
      config: {},
    };
    useWorkflowStore.getState().setGraph(
      {
        nodes: [...useWorkflowStore.getState().nodes, codeNode],
        edges: useWorkflowStore.getState().edges,
      },
      { workflowId: 'w1', name: '测试工作流', version: 1 },
    );
    const before = {
      nodes: useWorkflowStore.getState().nodes,
      edges: useWorkflowStore.getState().edges,
    };
    const perf: WFNode = {
      id: 'perf-1',
      type: 'agent.perf',
      position: { x: 600, y: 0 },
      config: {},
    };
    const agentEdge: WFEdge = {
      id: 'edge-agent',
      source: 'code',
      sourcePort: 'code',
      target: 'perf-1',
      targetPort: 'code',
    };

    useWorkflowStore.getState().commitSnapshot(
      'Agent: add perf',
      before,
      { nodes: [...before.nodes, perf], edges: [...before.edges, agentEdge] },
    );

    expect(useWorkflowStore.getState().nodes).toHaveLength(before.nodes.length + 1);
    expect(useWorkflowStore.getState().dirty).toBe(true);

    useWorkflowStore.getState().undo();
    expect(useWorkflowStore.getState().nodes).toEqual(before.nodes);
    expect(useWorkflowStore.getState().edges).toEqual(before.edges);
  });
});
