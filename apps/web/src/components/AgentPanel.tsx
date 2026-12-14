import { useState } from 'react';
import { ApiError, getWorkflow } from '../api/client';
import { runAgentStream } from '../api/agentStream';
import type { AgentResponse } from '../api/types';
import { saveCurrentWorkflow } from '../api/workflowActions';
import { useWorkflowStore } from '../store/workflowStore';
import { agentSnapshotIfCurrent } from './agentApply';

interface ChatMessage {
  role: 'user' | 'agent' | 'error';
  text: string;
  meta?: string;
}

export function AgentPanel() {
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);

  const execute = async (message: string) => {
    let retried = false;
    while (true) {
      if (useWorkflowStore.getState().dirty) {
        await saveCurrentWorkflow();
      }
      const state = useWorkflowStore.getState();
      if (!state.workflowId) throw new Error('工作流尚未加载');
      const requestRevision = state.revision;
      const before = { nodes: state.nodes, edges: state.edges };

      let result: AgentResponse;
      try {
        result = await runAgentStream(state.workflowId, {
          message,
          version: state.version,
          lockedNodeIds: state.selectedNodeId ? [state.selectedNodeId] : [],
        });
      } catch (error: unknown) {
        if (
          !retried &&
          error instanceof ApiError &&
          error.code === 'E_VERSION_CONFLICT'
        ) {
          retried = true;
          const latest = await getWorkflow(state.workflowId);
          useWorkflowStore.getState().setGraph(latest, {
            workflowId: latest.id,
            name: latest.name,
            version: latest.version,
          });
          continue;
        }
        throw error;
      }

      const current = useWorkflowStore.getState();
      if (
        (result.ops ?? []).length > 0 &&
        current.revision !== requestRevision
      ) {
        throw new Error('画布在 Agent 处理中发生变化，请重新提交');
      }
      if (result.version !== current.version) {
        if (!retried) {
          retried = true;
          const latest = await getWorkflow(state.workflowId);
          useWorkflowStore.getState().setGraph(latest, {
            workflowId: latest.id,
            name: latest.name,
            version: latest.version,
          });
          continue;
        }
        throw new Error('工作流版本已变化，请刷新后重试');
      }

      const snapshot = agentSnapshotIfCurrent(
        result,
        requestRevision,
        current.revision,
      );
      if (snapshot) {
        current.commitSnapshot(
          `Agent: ${result.message}`,
          before,
          snapshot,
        );
      }
      return result;
    }
  };

  const send = async () => {
    const message = input.trim();
    if (!message || busy) return;
    setInput('');
    setBusy(true);
    setMessages((current) => [...current, { role: 'user', text: message }]);

    try {
      const result = await execute(message);
      setMessages((current) => [
        ...current,
        {
          role: 'agent',
          text: result.message,
          meta: `${result.llmMode ?? 'mock'} · attempts ${
            result.attempts ?? 1
          } · ${result.tokens ?? 0} tokens`,
        },
      ]);
    } catch (error: unknown) {
      const text = error instanceof Error ? error.message : 'Agent 请求失败';
      setMessages((current) => [
        ...current,
        { role: 'error', text },
      ]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="agent-panel">
      <div className="agent-panel__messages">
        {messages.length === 0 ? (
          <p className="run-panel__hint">
            用自然语言改图，例如「在代码后面加一个性能 Agent」。
          </p>
        ) : (
          messages.map((item, index) => (
            <div
              className={`agent-panel__message agent-panel__message--${item.role}`}
              key={`${item.role}-${index}`}
            >
              {item.text}
              {item.meta ? (
                <div className="agent-panel__meta">{item.meta}</div>
              ) : null}
            </div>
          ))
        )}
      </div>
      <div className="agent-panel__composer">
        <textarea
          rows={3}
          value={input}
          placeholder="描述要如何修改画布…"
          onChange={(event) => setInput(event.target.value)}
        />
        <button onClick={send} disabled={busy || input.trim() === ''}>
          {busy ? '提交中…' : '发送'}
        </button>
      </div>
    </div>
  );
}
