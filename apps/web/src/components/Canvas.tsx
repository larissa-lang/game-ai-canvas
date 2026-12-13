import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  type Connection,
  type Node,
  type NodeChange,
  type NodeTypes,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { useCallback, useMemo, useRef, useState, type MouseEvent as ReactMouseEvent } from 'react';
import type { XY } from '../graph/commands';
import { canConnect } from '../graph/validation';
import { AgentNode } from './nodes/AgentNode';
import { useRunStore } from '../store/runStore';
import { useWorkflowStore, type AgentNodeData } from '../store/workflowStore';

const nodeTypes = { agentNode: AgentNode } satisfies NodeTypes;

export function Canvas() {
  const nodes = useWorkflowStore((state) => state.nodes);
  const edges = useWorkflowStore((state) => state.edges);
  const specs = useWorkflowStore((state) => state.specs);
  const selectedNodeId = useWorkflowStore((state) => state.selectedNodeId);
  const selectedEdgeId = useWorkflowStore((state) => state.selectedEdgeId);
  const connect = useWorkflowStore((state) => state.connect);
  const selectNode = useWorkflowStore((state) => state.selectNode);
  const selectEdge = useWorkflowStore((state) => state.selectEdge);
  const setNodePosition = useWorkflowStore((state) => state.setNodePosition);
  const commitMove = useWorkflowStore((state) => state.commitMove);
  const nodeRuns = useRunStore((state) => state.nodeRuns);
  const dragStart = useRef(new Map<string, XY>());
  const [measured, setMeasured] = useState<Record<string, { width: number; height: number }>>({});

  const specMap = useMemo(() => new Map(specs.map((spec) => [spec.type, spec])), [specs]);

  const rfNodes = useMemo<Node<AgentNodeData>[]>(() => {
    return nodes.flatMap((node) => {
      const spec = specMap.get(node.type);
      if (!spec) return [];
      return [
        {
          id: node.id,
          type: 'agentNode',
          position: node.position,
          selected: node.id === selectedNodeId,
          measured: measured[node.id],
          data: {
            spec,
            config: node.config ?? {},
            runStatus: nodeRuns[node.id]?.status ?? null,
            attempt: nodeRuns[node.id]?.attempt ?? null,
          },
        },
      ];
    });
  }, [nodes, specMap, selectedNodeId, measured, nodeRuns]);

  const rfEdges = useMemo(
    () =>
      edges.map((edge) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        sourceHandle: edge.sourcePort,
        targetHandle: edge.targetPort,
        selected: edge.id === selectedEdgeId,
      })),
    [edges, selectedEdgeId],
  );

  const onNodesChange = useCallback(
    (changes: NodeChange<Node<AgentNodeData>>[]) => {
      for (const change of changes) {
        if (change.type === 'dimensions' && change.dimensions) {
          const dimensions = change.dimensions;
          setMeasured((current) => ({ ...current, [change.id]: dimensions }));
          continue;
        }
        if (change.type === 'position' && change.position) {
          setNodePosition(change.id, change.position);
        }
      }
    },
    [setNodePosition],
  );

  const isValidConnection = useCallback(
    (
      connection:
        | Connection
        | {
            source: string | null;
            target: string | null;
            sourceHandle?: string | null;
            targetHandle?: string | null;
          },
    ) => {
      if (!connection.source || !connection.target) return false;
      if (!connection.sourceHandle || !connection.targetHandle) return false;
      return canConnect(nodes, edges, specMap, {
        source: connection.source,
        sourcePort: connection.sourceHandle,
        target: connection.target,
        targetPort: connection.targetHandle,
      }).ok;
    },
    [nodes, edges, specMap],
  );

  const onConnect = useCallback(
    (connection: Connection) => {
      if (!connection.source || !connection.target) return;
      if (!connection.sourceHandle || !connection.targetHandle) return;
      connect({
        source: connection.source,
        sourcePort: connection.sourceHandle,
        target: connection.target,
        targetPort: connection.targetHandle,
      });
    },
    [connect],
  );

  const onNodeDragStart = useCallback((_: MouseEvent | TouchEvent, node: Node<AgentNodeData>) => {
    dragStart.current.set(node.id, node.position);
  }, []);

  const onNodeDragStop = useCallback(
    (_: MouseEvent | TouchEvent, node: Node<AgentNodeData>) => {
      const before = dragStart.current.get(node.id);
      dragStart.current.delete(node.id);
      if (before) commitMove(node.id, before, node.position);
    },
    [commitMove],
  );

  const onNodeClick = useCallback(
    (_: ReactMouseEvent, node: Node<AgentNodeData>) => selectNode(node.id),
    [selectNode],
  );

  const onEdgeClick = useCallback(
    (_: ReactMouseEvent, edge: { id: string }) => selectEdge(edge.id),
    [selectEdge],
  );

  const onPaneClick = useCallback(() => {
    selectNode(null);
    selectEdge(null);
  }, [selectNode, selectEdge]);

  return (
    <div className="canvas">
      <ReactFlow
        nodes={rfNodes}
        edges={rfEdges}
        nodeTypes={nodeTypes}
        onNodesChange={onNodesChange}
        onConnect={onConnect}
        isValidConnection={isValidConnection}
        onNodeDragStart={onNodeDragStart}
        onNodeDragStop={onNodeDragStop}
        onNodeClick={onNodeClick}
        onEdgeClick={onEdgeClick}
        onPaneClick={onPaneClick}
        deleteKeyCode={null}
        fitView
      >
        <Background />
        <Controls />
        <MiniMap />
      </ReactFlow>
    </div>
  );
}
