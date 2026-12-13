import { Handle, Position, type Node, type NodeProps } from '@xyflow/react';
import type { AgentNodeData } from '../../store/workflowStore';

const PORT_TOP = 64;
const PORT_GAP = 26;

export function AgentNode({ data, selected }: NodeProps<Node<AgentNodeData>>) {
  const { spec, config, runStatus, attempt } = data;
  const model = typeof config.model === 'string' ? config.model : '';
  const outputsTop = PORT_TOP + spec.inputs.length * PORT_GAP + (spec.inputs.length > 0 ? 8 : 0);

  return (
    <div
      className={`agent-node agent-node--${spec.category}${
        runStatus ? ` agent-node--${runStatus}` : ''
      }${selected ? ' is-selected' : ''}`}
    >
      <div className="agent-node__header">
        <span className="agent-node__title">{spec.title}</span>
        <span className="agent-node__type">{spec.type}</span>
        {runStatus ? (
          <span className={`agent-node__status agent-node__status--${runStatus}`}>
            {runStatus}
            {attempt ? ` #${attempt}` : ''}
          </span>
        ) : null}
      </div>
      <div className="agent-node__body">
        <div className="agent-node__ports">
          {spec.inputs.map((port) => (
            <div className="agent-node__port" key={`in-${port.name}`}>
              <span>{port.name}</span>
            </div>
          ))}
          {spec.outputs.map((port) => (
            <div className="agent-node__port agent-node__port--out" key={`out-${port.name}`}>
              <span>{port.name}</span>
            </div>
          ))}
        </div>
        {model ? <div className="agent-node__meta">{model}</div> : null}
      </div>
      {spec.inputs.map((port, index) => (
        <Handle
          key={`handle-in-${port.name}`}
          id={port.name}
          type="target"
          position={Position.Left}
          style={{ top: PORT_TOP + index * PORT_GAP }}
        />
      ))}
      {spec.outputs.map((port, index) => (
        <Handle
          key={`handle-out-${port.name}`}
          id={port.name}
          type="source"
          position={Position.Right}
          style={{ top: outputsTop + index * PORT_GAP }}
        />
      ))}
    </div>
  );
}
