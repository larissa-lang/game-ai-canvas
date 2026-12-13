import { useWorkflowStore } from '../store/workflowStore';

export function Toolbar() {
  const name = useWorkflowStore((state) => state.name);
  const version = useWorkflowStore((state) => state.version);
  const dirty = useWorkflowStore((state) => state.dirty);
  const past = useWorkflowStore((state) => state.past);
  const future = useWorkflowStore((state) => state.future);
  const undo = useWorkflowStore((state) => state.undo);
  const redo = useWorkflowStore((state) => state.redo);
  const renameWorkflow = useWorkflowStore((state) => state.renameWorkflow);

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
    </header>
  );
}
