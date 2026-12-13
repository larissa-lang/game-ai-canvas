import type { InputPortSpec, NodeSpec, OutputPortSpec, WFEdge, WFNode } from '../api/types';

export type SpecMap = Map<string, NodeSpec>;

export interface ConnectionInput {
  source: string;
  sourcePort: string;
  target: string;
  targetPort: string;
}

export type ConnectResult =
  | { ok: true }
  | { ok: false; code: string; message: string };

type PortLike = InputPortSpec | OutputPortSpec;

function fail(code: string, message: string): ConnectResult {
  return { ok: false, code, message };
}

function findPort(ports: PortLike[], name: string): PortLike | undefined {
  return ports.find((port) => port.name === name);
}

export function wouldCreateCycle(edges: WFEdge[], source: string, target: string): boolean {
  if (source === target) return true;
  const adjacency = new Map<string, string[]>();
  for (const edge of edges) {
    const next = adjacency.get(edge.source) ?? [];
    next.push(edge.target);
    adjacency.set(edge.source, next);
  }
  const stack = [target];
  const seen = new Set<string>();
  while (stack.length > 0) {
    const current = stack.pop();
    if (current === undefined) break;
    if (current === source) return true;
    if (seen.has(current)) continue;
    seen.add(current);
    for (const next of adjacency.get(current) ?? []) stack.push(next);
  }
  return false;
}

export function canConnect(
  nodes: WFNode[],
  edges: WFEdge[],
  specs: SpecMap,
  input: ConnectionInput,
): ConnectResult {
  const sourceNode = nodes.find((node) => node.id === input.source);
  const targetNode = nodes.find((node) => node.id === input.target);
  if (!sourceNode || !targetNode) {
    return fail('E_BAD_REF', '连线引用了不存在的节点');
  }

  const sourceSpec = specs.get(sourceNode.type);
  const targetSpec = specs.get(targetNode.type);
  if (!sourceSpec || !targetSpec) {
    return fail('E_UNKNOWN_TYPE', '节点类型未注册');
  }

  const sourcePort = findPort(sourceSpec.outputs, input.sourcePort);
  const targetPort = findPort(targetSpec.inputs, input.targetPort);
  if (!sourcePort || !targetPort) {
    return fail('E_PORT_MISMATCH', '端口不存在');
  }
  if (sourcePort.type !== targetPort.type) {
    return fail('E_PORT_MISMATCH', `端口类型不兼容：${sourcePort.type} → ${targetPort.type}`);
  }

  const occupied = edges.some(
    (edge) => edge.target === input.target && edge.targetPort === input.targetPort,
  );
  if (occupied) {
    return fail('E_PORT_OCCUPIED', `输入端口 ${input.target}.${input.targetPort} 已有连线`);
  }

  if (wouldCreateCycle(edges, input.source, input.target)) {
    return fail('E_CYCLE', '该连线会形成环');
  }

  return { ok: true };
}
