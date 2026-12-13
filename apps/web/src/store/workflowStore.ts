import { create } from 'zustand';
import type { NodeSpec, NodeStatus, WFEdge, WFNode } from '../api/types';
import { applyCommand, type GraphCommand, type GraphSnapshot, type XY } from '../graph/commands';
import { canConnect, type ConnectionInput } from '../graph/validation';

export interface AgentNodeData extends Record<string, unknown> {
  spec: NodeSpec;
  config: Record<string, unknown>;
  runStatus: NodeStatus | null;
  attempt: number | null;
}

interface WorkflowState extends GraphSnapshot {
  workflowId: string | null;
  name: string;
  version: number;
  revision: number;
  specs: NodeSpec[];
  selectedNodeId: string | null;
  selectedEdgeId: string | null;
  past: GraphCommand[];
  future: GraphCommand[];
  dirty: boolean;
  saving: boolean;
  setSpecs: (specs: NodeSpec[]) => void;
  setGraph: (
    graph: GraphSnapshot,
    meta: { workflowId: string; name: string; version: number },
  ) => void;
  resetGraph: (name: string) => void;
  commit: (label: string, mutate: (graph: GraphSnapshot) => GraphSnapshot) => void;
  commitSnapshot: (label: string, before: GraphSnapshot, after: GraphSnapshot) => void;
  undo: () => void;
  redo: () => void;
  addNode: (nodeType: string) => void;
  removeNode: (nodeId: string) => void;
  connect: (input: ConnectionInput) => { ok: true } | { ok: false; code: string; message: string };
  disconnect: (edgeId: string) => void;
  deleteSelection: () => void;
  updateConfig: (nodeId: string, patch: Record<string, unknown>) => void;
  setNodePosition: (nodeId: string, position: XY) => void;
  commitMove: (nodeId: string, before: XY, after: XY) => void;
  selectNode: (nodeId: string | null) => void;
  selectEdge: (edgeId: string | null) => void;
  renameWorkflow: (name: string) => void;
  setSaving: (saving: boolean) => void;
  applySaveResult: (
    saved: { id: string; name: string; version: number },
    revisionAtSave: number,
  ) => void;
}

function specMap(specs: NodeSpec[]): Map<string, NodeSpec> {
  return new Map(specs.map((spec) => [spec.type, spec]));
}

function keepSelection(state: WorkflowState, graph: GraphSnapshot) {
  return {
    selectedNodeId:
      state.selectedNodeId && graph.nodes.some((node) => node.id === state.selectedNodeId)
        ? state.selectedNodeId
        : null,
    selectedEdgeId:
      state.selectedEdgeId && graph.edges.some((edge) => edge.id === state.selectedEdgeId)
        ? state.selectedEdgeId
        : null,
  };
}

export const useWorkflowStore = create<WorkflowState>((set, get) => ({
  workflowId: null,
  name: '未命名工作流',
  version: 0,
  revision: 0,
  specs: [],
  nodes: [],
  edges: [],
  selectedNodeId: null,
  selectedEdgeId: null,
  past: [],
  future: [],
  dirty: false,
  saving: false,

  setSpecs: (specs) => set({ specs }),
  setGraph: (graph, meta) =>
    set({
      nodes: graph.nodes,
      edges: graph.edges,
      workflowId: meta.workflowId,
      name: meta.name,
      version: meta.version,
      revision: 0,
      past: [],
      future: [],
      dirty: false,
      saving: false,
      selectedNodeId: null,
      selectedEdgeId: null,
    }),
  resetGraph: (name) =>
    set({
      workflowId: null,
      name,
      version: 0,
      revision: 0,
      nodes: [],
      edges: [],
      past: [],
      future: [],
      dirty: false,
      saving: false,
      selectedNodeId: null,
      selectedEdgeId: null,
    }),
  renameWorkflow: (name) => {
    const state = get();
    if (state.name === name) return;
    set({ name, dirty: true, revision: state.revision + 1 });
  },
  setSaving: (saving) => set({ saving }),
  applySaveResult: (saved, revisionAtSave) => {
    const state = get();
    if (state.revision === revisionAtSave) {
      set({
        workflowId: saved.id,
        name: saved.name,
        version: saved.version,
        dirty: false,
        saving: false,
      });
      return;
    }
    // 保存期间又发生了编辑：保留 dirty 和当前 name，只同步服务端 id/version。
    set({ workflowId: saved.id, version: saved.version, saving: false });
  },

  commitSnapshot: (label, before, after) => {
    const state = get();
    if (before.nodes === after.nodes && before.edges === after.edges) return;
    set({
      ...after,
      past: [...state.past, { label, before, after }],
      future: [],
      dirty: true,
      revision: state.revision + 1,
      ...keepSelection(state, after),
    });
  },

  commit: (label, mutate) => {
    const state = get();
    const before: GraphSnapshot = { nodes: state.nodes, edges: state.edges };
    const after = mutate(before);
    get().commitSnapshot(label, before, after);
  },

  undo: () => {
    const state = get();
    const command = state.past[state.past.length - 1];
    if (!command) return;
    const next = applyCommand(command, -1);
    set({
      ...next,
      past: state.past.slice(0, -1),
      future: [command, ...state.future],
      dirty: true,
      revision: state.revision + 1,
      ...keepSelection(state, next),
    });
  },

  redo: () => {
    const state = get();
    const command = state.future[0];
    if (!command) return;
    const next = applyCommand(command, 1);
    set({
      ...next,
      past: [...state.past, command],
      future: state.future.slice(1),
      dirty: true,
      revision: state.revision + 1,
      ...keepSelection(state, next),
    });
  },

  addNode: (nodeType) => {
    const state = get();
    const spec = specMap(state.specs).get(nodeType);
    if (!spec) return;
    const offset = state.nodes.length * 36;
    const node: WFNode = {
      id: crypto.randomUUID(),
      type: nodeType,
      position: { x: 80 + offset, y: 80 + offset },
      config: structuredClone(spec.defaultConfig),
    };
    state.commit('添加节点', (graph) => ({
      nodes: [...graph.nodes, node],
      edges: graph.edges,
    }));
    set({ selectedNodeId: node.id, selectedEdgeId: null });
  },

  removeNode: (nodeId) => {
    const state = get();
    if (!state.nodes.some((node) => node.id === nodeId)) return;
    state.commit('删除节点', (graph) => ({
      nodes: graph.nodes.filter((node) => node.id !== nodeId),
      edges: graph.edges.filter(
        (edge) => edge.source !== nodeId && edge.target !== nodeId,
      ),
    }));
  },

  connect: (input) => {
    const state = get();
    const result = canConnect(state.nodes, state.edges, specMap(state.specs), input);
    if (!result.ok) return result;
    const edge: WFEdge = {
      id: crypto.randomUUID(),
      source: input.source,
      sourcePort: input.sourcePort,
      target: input.target,
      targetPort: input.targetPort,
    };
    state.commit('连接节点', (graph) => ({
      nodes: graph.nodes,
      edges: [...graph.edges, edge],
    }));
    return { ok: true };
  },

  disconnect: (edgeId) => {
    const state = get();
    if (!state.edges.some((edge) => edge.id === edgeId)) return;
    state.commit('删除连线', (graph) => ({
      nodes: graph.nodes,
      edges: graph.edges.filter((edge) => edge.id !== edgeId),
    }));
  },

  deleteSelection: () => {
    const state = get();
    if (state.selectedEdgeId) {
      state.disconnect(state.selectedEdgeId);
      return;
    }
    if (state.selectedNodeId) {
      state.removeNode(state.selectedNodeId);
    }
  },

  updateConfig: (nodeId, patch) => {
    const state = get();
    const node = state.nodes.find((item) => item.id === nodeId);
    if (!node) return;
    const before = structuredClone(node.config ?? {});
    const after = { ...before, ...patch };
    if (JSON.stringify(before) === JSON.stringify(after)) return;
    state.commit('修改配置', (graph) => ({
      nodes: graph.nodes.map((item) =>
        item.id === nodeId ? { ...item, config: after } : item,
      ),
      edges: graph.edges,
    }));
  },

  setNodePosition: (nodeId, position) => {
    const state = get();
    const node = state.nodes.find((item) => item.id === nodeId);
    if (!node) return;
    if (node.position.x === position.x && node.position.y === position.y) return;
    // 拖拽中的临时位置只更新画布；dirty/revision 由 commitMove 在拖拽结束时提交。
    set({
      nodes: state.nodes.map((item) =>
        item.id === nodeId ? { ...item, position } : item,
      ),
    });
  },

  commitMove: (nodeId, before, after) => {
    if (before.x === after.x && before.y === after.y) return;
    const state = get();
    if (!state.nodes.some((node) => node.id === nodeId)) return;
    const withPosition = (position: XY): GraphSnapshot => ({
      nodes: state.nodes.map((node) =>
        node.id === nodeId ? { ...node, position } : node,
      ),
      edges: state.edges,
    });
    state.commitSnapshot('移动节点', withPosition(before), withPosition(after));
  },

  selectNode: (nodeId) => set({ selectedNodeId: nodeId, selectedEdgeId: null }),
  selectEdge: (edgeId) => set({ selectedEdgeId: edgeId, selectedNodeId: null }),
}));
