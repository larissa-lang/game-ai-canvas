import type {
  FaultSpec,
  NodeSpec,
  RunDetail,
  RunSummary,
  WFEdge,
  WFNode,
  Workflow,
  WorkflowSummary,
} from './types';

export interface CreateWorkflowInput {
  name: string;
  nodes: WFNode[];
  edges: WFEdge[];
}

export interface UpdateWorkflowInput {
  name: string;
  version: number;
  nodes: WFNode[];
  edges: WFEdge[];
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export async function apiErrorFromResponse(
  response: Response,
): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null);
  const detail = isRecord(body) && isRecord(body.detail) ? body.detail : null;
  const code =
    detail && typeof detail.code === 'string'
      ? detail.code
      : `E_HTTP_${response.status}`;
  const message =
    detail && typeof detail.message === 'string'
      ? detail.message
      : `请求失败（HTTP ${response.status}）`;
  return new ApiError(response.status, code, message);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  });

  if (!response.ok) {
    throw await apiErrorFromResponse(response);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function getNodeTypes(): Promise<NodeSpec[]> {
  return request<NodeSpec[]>('/api/node-types');
}

export function listWorkflows(): Promise<WorkflowSummary[]> {
  return request<WorkflowSummary[]>('/api/workflows');
}

export function getWorkflow(id: string): Promise<Workflow> {
  return request<Workflow>(`/api/workflows/${id}`);
}

export function createWorkflow(input: CreateWorkflowInput): Promise<Workflow> {
  return request<Workflow>('/api/workflows', {
    method: 'POST',
    body: JSON.stringify({ name: input.name, nodes: input.nodes, edges: input.edges }),
  });
}

export function updateWorkflow(id: string, input: UpdateWorkflowInput): Promise<Workflow> {
  return request<Workflow>(`/api/workflows/${id}`, {
    method: 'PUT',
    body: JSON.stringify(input),
  });
}

export function startRun(workflowId: string, faults: FaultSpec[] = []): Promise<RunSummary> {
  return request<RunSummary>(`/api/workflows/${workflowId}/runs`, {
    method: 'POST',
    body: JSON.stringify({ faults }),
  });
}

export function getRun(runId: string): Promise<RunDetail> {
  return request<RunDetail>(`/api/runs/${runId}`);
}

export function listRuns(workflowId: string, limit = 20): Promise<RunSummary[]> {
  return request<RunSummary[]>(`/api/workflows/${workflowId}/runs?limit=${limit}`);
}

export function resumeRun(runId: string, fromNodeId: string): Promise<RunSummary> {
  return request<RunSummary>(
    `/api/runs/${runId}/resume?from=${encodeURIComponent(fromNodeId)}`,
    { method: 'POST' },
  );
}
