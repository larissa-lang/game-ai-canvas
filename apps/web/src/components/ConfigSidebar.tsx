import { useEffect, useState } from 'react';
import { useWorkflowStore } from '../store/workflowStore';
import { parseConfigJsonDraft } from './configValue';

export function ConfigSidebar() {
  const nodes = useWorkflowStore((state) => state.nodes);
  const specs = useWorkflowStore((state) => state.specs);
  const selectedNodeId = useWorkflowStore((state) => state.selectedNodeId);
  const updateConfig = useWorkflowStore((state) => state.updateConfig);
  const node = nodes.find((item) => item.id === selectedNodeId);
  const spec = node ? specs.find((item) => item.type === node.type) : undefined;
  const [draft, setDraft] = useState<Record<string, unknown>>({});
  const [jsonDrafts, setJsonDrafts] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setDraft(node ? structuredClone(node.config ?? {}) : {});
    setJsonDrafts({});
    setError(null);
  }, [node?.id, node?.config]);

  if (!node || !spec) {
    return (
      <aside className="sidebar">
        <h2>参数</h2>
        <p className="sidebar__hint">选中一个节点后编辑参数。</p>
      </aside>
    );
  }

  const commit = (key: string, value: unknown) => {
    setDraft((current) => ({ ...current, [key]: value }));
    updateConfig(node.id, { [key]: value });
  };

  const renderField = (key: string, value: unknown) => {
    if (typeof value === 'string') {
      const long = key === 'prompt' || key === 'text';
      return (
        <label className="field" key={key}>
          <span>{key}</span>
          {long ? (
            <textarea
              rows={5}
              value={String(draft[key] ?? value)}
              onChange={(event) => setDraft((current) => ({ ...current, [key]: event.target.value }))}
              onBlur={() => commit(key, String(draft[key] ?? ''))}
            />
          ) : (
            <input
              value={String(draft[key] ?? value)}
              onChange={(event) => setDraft((current) => ({ ...current, [key]: event.target.value }))}
              onBlur={() => commit(key, String(draft[key] ?? ''))}
            />
          )}
        </label>
      );
    }

    if (typeof value === 'number') {
      return (
        <label className="field" key={key}>
          <span>{key}</span>
          <input
            type="number"
            value={Number(draft[key] ?? value)}
            onChange={(event) =>
              setDraft((current) => ({ ...current, [key]: Number(event.target.value) }))
            }
            onBlur={() => commit(key, Number(draft[key] ?? 0))}
          />
        </label>
      );
    }

    if (typeof value === 'boolean') {
      return (
        <label className="field field--inline" key={key}>
          <input
            type="checkbox"
            checked={Boolean(draft[key] ?? value)}
            onChange={(event) => commit(key, event.target.checked)}
          />
          <span>{key}</span>
        </label>
      );
    }

    const currentValue = draft[key] ?? value;
    const text = jsonDrafts[key] ?? JSON.stringify(currentValue, null, 2);
    return (
      <label className="field" key={key}>
        <span>{key}（JSON）</span>
        <textarea
          rows={4}
          value={text}
          onChange={(event) => {
            setJsonDrafts((current) => ({ ...current, [key]: event.target.value }));
          }}
          onBlur={() => {
            const result = parseConfigJsonDraft(jsonDrafts[key], currentValue);
            if (result === null) return;
            if (!result.ok) {
              setError(`${key} ${result.error}`);
              return;
            }
            setError(null);
            commit(key, result.value);
          }}
        />
      </label>
    );
  };

  return (
    <aside className="sidebar">
      <h2>{spec.title}</h2>
      <p className="sidebar__type">{spec.type}</p>
      {error ? <p className="sidebar__error">{error}</p> : null}
      {Object.entries(spec.defaultConfig).map(([key, value]) => renderField(key, value))}
    </aside>
  );
}
