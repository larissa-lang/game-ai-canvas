import type { components } from './schema';

type Schemas = components['schemas'];

export type PortType = Schemas['PortType'];
export type InputPortSpec = Schemas['InputPortSpec'];
export type OutputPortSpec = Schemas['OutputPortSpec'];
export type NodeSpec = Schemas['NodeSpec'];
export type WFNode = Schemas['WFNode'];
export type WFEdge = Schemas['WFEdge'];
export type Workflow = Schemas['Workflow'];
export type WorkflowSummary = Schemas['WorkflowSummary'];
export type RunStatus = Schemas['RunStatus'];
export type NodeStatus = Schemas['NodeRunStatus'];
export type FaultSpec = Schemas['FaultSpec'];
export type RunCreate = Schemas['RunCreate'];
export type NodeRun = Schemas['NodeRun'];
export type RunSummary = Schemas['RunSummary'];
export type RunDetail = Schemas['RunDetail'];
export type RunEvent = Schemas['RunEvent'];
export type AddNodeOp = Schemas['AddNodeOp'];
export type RemoveNodeOp = Schemas['RemoveNodeOp'];
export type ConnectOp = Schemas['ConnectOp'];
export type DisconnectOp = Schemas['DisconnectOp'];
export type UpdateConfigOp = Schemas['UpdateConfigOp'];
export type AgentOp =
  | AddNodeOp
  | RemoveNodeOp
  | ConnectOp
  | DisconnectOp
  | UpdateConfigOp;
export type AgentRequest = Schemas['AgentRequest'];
export type AgentResponse = Schemas['AgentResponse'];
