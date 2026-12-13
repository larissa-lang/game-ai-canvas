import { useWorkflowStore } from '../store/workflowStore';

export function NodePalette() {
  const specs = useWorkflowStore((state) => state.specs);
  const addNode = useWorkflowStore((state) => state.addNode);

  return (
    <aside className="palette">
      <h2>节点</h2>
      {specs.map((spec) => (
        <button key={spec.type} className="palette__item" onClick={() => addNode(spec.type)}>
          <span>{spec.title}</span>
          <small>{spec.type}</small>
        </button>
      ))}
    </aside>
  );
}
