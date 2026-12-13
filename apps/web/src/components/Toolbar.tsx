import { useState } from 'react';
import { ApiError, startRun } from '../api/client';
import { saveCurrentWorkflow } from '../api/workflowActions';
import type { FaultSpec } from '../api/types';
import { useRunStore } from '../store/runStore';
import { useWorkflowStore } from '../store/workflowStore';

export function Toolbar() {
  const name = useWorkflowStore((state) => state.name);
  const version = useWorkflowStore((state) => state.version);
  const workflowId = useWorkflowStore((state) => state.workflowId);
  const dirty = useWorkflowStore((state) => state.dirty);
  const saving = useWorkflowStore((state) => state.saving);
  const past = useWorkflowStore((state) => state.past);
  const future = useWorkflowStore((state) => state.future);
  const undo = useWorkflowStore((state) => state.undo);
  const redo = useWorkflowStore((state) => state.redo);
  const renameWorkflow = useWorkflowStore((state) => state.renameWorkflow);
  const setSaving = useWorkflowStore((state) => state.setSaving);
  const running = useRunStore(
    (state) => state.status === 'queued' || state.status === 'running',
  );
  const [saveError, setSaveError] = useState<string | null>(null);
  const [faultReview, setFaultReview] = useState(false);
  const [starting, setStarting] = useState(false);

  const save = async () => {
    setSaveError(null);
    setSaving(true);
    try {
      await saveCurrentWorkflow();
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

  const run = async () => {
    setSaveError(null);
    setStarting(true);
    try {
      let workflow = useWorkflowStore.getState();
      if (workflow.dirty) {
        await saveCurrentWorkflow();
        // 保存可能创建新 workflow，必须重新读取 workflowId/version。
        workflow = useWorkflowStore.getState();
      }
      if (!workflow.workflowId) throw new Error('工作流尚未加载');
      const review = workflow.nodes.find((node) => node.type === 'agent.review');
      const faults: FaultSpec[] =
        faultReview && review
          ? [{ nodeId: review.id, kind: 'error', times: 1 }]
          : [];
      const started = await startRun(workflow.workflowId, faults);
      useRunStore.getState().start(started);
    } catch (error: unknown) {
      setSaveError(error instanceof Error ? error.message : '启动运行失败');
    } finally {
      setStarting(false);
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
      <label className="toolbar__fault">
        <input
          type="checkbox"
          checked={faultReview}
          onChange={(event) => setFaultReview(event.target.checked)}
        />
        故障注入 Review
      </label>
      <button onClick={run} disabled={running || saving || starting || !workflowId}>
        {running ? '运行中…' : '运行'}
      </button>
      {saveError ? <span className="toolbar__error">{saveError}</span> : null}
    </header>
  );
}
