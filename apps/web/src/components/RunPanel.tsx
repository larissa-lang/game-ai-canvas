import { useState } from 'react';
import { resumeRun } from '../api/client';
import { useRunStore } from '../store/runStore';
import { useWorkflowStore } from '../store/workflowStore';

function formatDuration(
  startedAt: string | null | undefined,
  endedAt: string | null | undefined,
): string {
  if (!startedAt || !endedAt) return '-';
  const ms = new Date(endedAt).getTime() - new Date(startedAt).getTime();
  if (!Number.isFinite(ms) || ms < 0) return '-';
  return `${(ms / 1000).toFixed(1)}s`;
}

export function RunPanel() {
  const runId = useRunStore((state) => state.runId);
  const status = useRunStore((state) => state.status);
  const llmMode = useRunStore((state) => state.llmMode);
  const nodeRuns = useRunStore((state) => state.nodeRuns);
  const logs = useRunStore((state) => state.logs);
  const error = useRunStore((state) => state.error);
  const selectedNodeId = useWorkflowStore((state) => state.selectedNodeId);
  const [resuming, setResuming] = useState(false);

  const selectedRun = selectedNodeId ? nodeRuns[selectedNodeId] : undefined;
  const output = selectedRun?.output ?? {};
  const image = typeof output.image === 'string' && output.image ? output.image : null;
  const code = typeof output.code === 'string' && output.code ? output.code : null;
  const hasOutput = Object.keys(output).length > 0;
  const orderedRuns = Object.values(nodeRuns).sort((a, b) =>
    a.nodeId.localeCompare(b.nodeId),
  );
  const failedNode = Object.values(nodeRuns).find((nodeRun) => nodeRun.status === 'failed');

  if (!runId) {
    return (
      <div className="run-panel">
        <p className="run-panel__hint">还没有运行记录。点击工具栏的「运行」开始。</p>
      </div>
    );
  }

  const resume = async () => {
    if (!failedNode) return;
    setResuming(true);
    try {
      const resumed = await resumeRun(runId, failedNode.nodeId);
      useRunStore.getState().start(resumed);
    } catch (resumeError: unknown) {
      useRunStore
        .getState()
        .setError(
          resumeError instanceof Error ? resumeError.message : '恢复运行失败',
        );
    } finally {
      setResuming(false);
    }
  };

  return (
    <div className="run-panel">
      <div className="run-panel__summary">
        <span className={`run-panel__status run-panel__status--${status ?? 'unknown'}`}>
          {status ?? 'unknown'}
        </span>
        <span className="run-panel__mode">LLM: {llmMode ?? '-'}</span>
      </div>
      {error ? <p className="sidebar__error">{error}</p> : null}
      {status === 'failed' && failedNode ? (
        <button className="run-panel__resume" onClick={resume} disabled={resuming}>
          {resuming ? '恢复中…' : `从失败节点恢复（${failedNode.nodeId}）`}
        </button>
      ) : null}

      <h3 className="run-panel__heading">节点</h3>
      <div className="run-panel__nodes">
        {orderedRuns.map((nodeRun) => (
          <div className="run-panel__node" key={nodeRun.nodeId}>
            <div className="run-panel__node-title">
              <span>{nodeRun.nodeId}</span>
              <span className={`run-panel__status run-panel__status--${nodeRun.status}`}>
                {nodeRun.status}
                {nodeRun.attempt ? ` #${nodeRun.attempt}` : ''}
              </span>
            </div>
            <div className="run-panel__node-meta">
              耗时 {formatDuration(nodeRun.startedAt, nodeRun.endedAt)} · tokens{' '}
              {nodeRun.tokens ?? 0} · ${(nodeRun.cost ?? 0).toFixed(4)}
            </div>
            {nodeRun.error && typeof nodeRun.error.message === 'string' ? (
              <div className="run-panel__error">{nodeRun.error.message}</div>
            ) : null}
          </div>
        ))}
      </div>

      <h3 className="run-panel__heading">输出预览</h3>
      {!selectedRun ? (
        <p className="run-panel__hint">选中画布节点后查看输出。</p>
      ) : image ? (
        <img src={image} alt="art" />
      ) : code ? (
        <pre>{code}</pre>
      ) : hasOutput ? (
        <pre>{JSON.stringify(output, null, 2)}</pre>
      ) : (
        <p className="run-panel__hint">该节点暂无输出。</p>
      )}

      <h3 className="run-panel__heading">日志</h3>
      {logs.length === 0 ? (
        <p className="run-panel__hint">暂无日志。</p>
      ) : (
        <ul className="run-panel__logs">
          {logs.map((log) => (
            <li key={log.seq} className={`run-panel__log run-panel__log--${log.level}`}>
              <span className="run-panel__log-seq">#{log.seq}</span>
              {log.nodeId ? <span className="run-panel__log-node">{log.nodeId}</span> : null}
              <span>[{log.level}] {log.message}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
