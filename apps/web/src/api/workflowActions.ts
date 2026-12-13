import { createWorkflow, updateWorkflow } from './client';
import { useWorkflowStore } from '../store/workflowStore';

const STORAGE_KEY = 'game-ai-canvas:workflowId';

export async function saveCurrentWorkflow() {
  const state = useWorkflowStore.getState();
  const revisionAtSave = state.revision;
  const base = { name: state.name, nodes: state.nodes, edges: state.edges };
  const saved = state.workflowId
    ? await updateWorkflow(state.workflowId, { ...base, version: state.version })
    : await createWorkflow(base);
  localStorage.setItem(STORAGE_KEY, saved.id);
  useWorkflowStore.getState().applySaveResult(saved, revisionAtSave);
  return saved;
}
