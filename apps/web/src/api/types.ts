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
