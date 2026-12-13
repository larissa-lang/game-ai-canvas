import { useEffect, useState } from 'react';
import {
  ApiError,
  createWorkflow,
  getNodeTypes,
  getRun,
  getWorkflow,
  listRuns,
  listWorkflows,
} from './api/client';
import { subscribeRunEvents } from './api/runEvents';
import { Canvas } from './components/Canvas';
import { NodePalette } from './components/NodePalette';
import { RightSidebar } from './components/RightSidebar';
import { Toolbar } from './components/Toolbar';
import { useRunStore } from './store/runStore';
import { useWorkflowStore } from './store/workflowStore';

const STORAGE_KEY = 'game-ai-canvas:workflowId';

// StrictMode 会重复执行 effect；模块级 Promise 保证初始化只启动一次。
let workspacePromise: Promise<void> | null = null;

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return (
    tag === 'INPUT' ||
    tag === 'TEXTAREA' ||
    tag === 'SELECT' ||
    target.isContentEditable
  );
}

async function loadWorkspace(): Promise<void> {
  const store = useWorkflowStore.getState();
  const specs = await getNodeTypes();
  store.setSpecs(specs);

  const storedId = localStorage.getItem(STORAGE_KEY);
  if (storedId) {
    try {
      const workflow = await getWorkflow(storedId);
      store.setGraph(workflow, {
        workflowId: workflow.id,
        name: workflow.name,
        version: workflow.version,
      });
      return;
    } catch (error: unknown) {
      // 只有明确的 404 才认为记录不存在；网络/服务端错误不能当作“不存在”。
      if (error instanceof ApiError && error.status === 404) {
        localStorage.removeItem(STORAGE_KEY);
      } else {
        throw error;
      }
    }
  }

  const summaries = await listWorkflows();
  if (summaries.length > 0) {
    const workflow = await getWorkflow(summaries[0].id);
    localStorage.setItem(STORAGE_KEY, workflow.id);
    store.setGraph(workflow, {
      workflowId: workflow.id,
      name: workflow.name,
      version: workflow.version,
    });
    return;
  }

  const created = await createWorkflow({
    name: '制作游戏角色',
    nodes: [],
    edges: [],
  });
  localStorage.setItem(STORAGE_KEY, created.id);
  store.setGraph(created, {
    workflowId: created.id,
    name: created.name,
    version: created.version,
  });
}

function ensureWorkspaceLoaded(): Promise<void> {
  if (workspacePromise === null) {
    // StrictMode 期间复用同一 Promise；失败后清空，下一次调用可重新加载。
    workspacePromise = loadWorkspace().catch((error: unknown) => {
      workspacePromise = null;
      throw error;
    });
  }
  return workspacePromise;
}

export default function App() {
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    ensureWorkspaceLoaded()
      .catch((error: unknown) => {
        if (!cancelled) {
          setLoadError(error instanceof Error ? error.message : '加载失败');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (loading || loadError) return;
    const workflowId = useWorkflowStore.getState().workflowId;
    if (!workflowId) return;
    let cancelled = false;
    useRunStore.getState().resetRun();

    void (async () => {
      try {
        const runs = await listRuns(workflowId, 1);
        if (cancelled || runs.length === 0) return;
        const detail = await getRun(runs[0].id);
        if (!cancelled) useRunStore.getState().setRunDetail(detail);
      } catch (error: unknown) {
        // 最近运行恢复失败不阻塞画布编辑，只在运行面板显示错误。
        if (!cancelled) {
          useRunStore
            .getState()
            .setError(
              error instanceof Error ? error.message : '最近运行恢复失败',
            );
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [loading, loadError]);

  const runId = useRunStore((state) => state.runId);
  const runStatus = useRunStore((state) => state.status);
  const reconnectNonce = useRunStore((state) => state.reconnectNonce);

  useEffect(() => {
    // 已结束的 run 不再订阅；否则服务端回放完立即关流，EventSource 会反复重连。
    if (!runId || (runStatus !== 'queued' && runStatus !== 'running')) return;
    const lastSeq = useRunStore.getState().lastSeq;
    return subscribeRunEvents(runId, lastSeq, (event) =>
      useRunStore.getState().applyEvent(event),
    );
  }, [runId, reconnectNonce, runStatus]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (isEditableTarget(event.target)) return;
      const mod = event.metaKey || event.ctrlKey;
      const state = useWorkflowStore.getState();
      if (mod && event.key.toLowerCase() === 'z') {
        event.preventDefault();
        if (event.shiftKey) state.redo();
        else state.undo();
        return;
      }
      if (event.key === 'Delete' || event.key === 'Backspace') {
        event.preventDefault();
        state.deleteSelection();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  if (loading) {
    return <main className="app-error">加载中…</main>;
  }

  if (loadError) {
    return <main className="app-error">加载失败：{loadError}</main>;
  }

  return (
    <div className="app">
      <Toolbar />
      <NodePalette />
      <Canvas />
      <RightSidebar />
    </div>
  );
}
