import { useState } from 'react';
import { ApiError, createWorkflow, updateWorkflow } from '../api/client';
import { useWorkflowStore } from '../store/workflowStore';

const STORAGE_KEY = 'game-ai-canvas:workflowId';

export function Toolbar() {
  const name = useWorkflowStore((state) => state.name);
  const version = useWorkflowStore((state) => state.version);
  const dirty = useWorkflowStore((state) => state.dirty);
  const saving = useWorkflowStore((state) => state.saving);
  const past = useWorkflowStore((state) => state.past);
  const future = useWorkflowStore((state) => state.future);
  const undo = useWorkflowStore((state) => state.undo);
  const redo = useWorkflowStore((state) => state.redo);
  const renameWorkflow = useWorkflowStore((state) => state.renameWorkflow);
  const applySaveResult = useWorkflowStore((state) => state.applySaveResult);
  const setSaving = useWorkflowStore((state) => state.setSaving);
  const [saveError, setSaveError] = useState<string | null>(null);

  const save = async () => {
    setSaveError(null);
    setSaving(true);
    try {
      const state = useWorkflowStore.getState();
      const revisionAtSave = state.revision;
      const base = {
        name: state.name,
        nodes: state.nodes,
        edges: state.edges,
      };
      const saved = state.workflowId
        ? await updateWorkflow(state.workflowId, { ...base, version: state.version })
        : await createWorkflow(base);
      localStorage.setItem(STORAGE_KEY, saved.id);
      // 只有保存期间 revision 未变化才清除 dirty；否则保留“未保存”状态。
      applySaveResult(saved, revisionAtSave);
    } catch (error: unknown) {
      if (error instanceof ApiError && error.code === 'E_VERSION_CONFLICT') {
        setSaveError('版本冲突：请刷新页面后重试');
      } else {
        setSaveError(error instanceof Error ? error.message : '保存失败');
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <header className="toolbar">
      <input
        className="toolbar__name"
        value={name}
        onChange={(event) => renameWorkflow(event.target.value)}
      />
      <span className="toolbar__version">v{version || '-'}</span>
      <span className="toolbar__dirty">{dirty ? '未保存' : '已保存'}</span>
      <button onClick={undo} disabled={past.length === 0}>撤销</button>
      <button onClick={redo} disabled={future.length === 0}>重做</button>
      <button onClick={save} disabled={saving}>{saving ? '保存中…' : '保存'}</button>
      {saveError ? <span className="toolbar__error">{saveError}</span> : null}
    </header>
  );
}
