import { apiErrorFromResponse } from './client';
import type { AgentOp, AgentRequest, AgentResponse } from './types';

interface AgentStreamHandlers {
  onOp?: (op: AgentOp) => void;
}

interface SseFrame {
  event: string;
  data: string;
}

function parseFrame(block: string): SseFrame | null {
  let event = 'message';
  const data: string[] = [];
  for (const line of block.split('\n')) {
    if (line.startsWith(':')) continue;
    if (line.startsWith('event:')) {
      event = line.slice('event:'.length).trim();
    } else if (line.startsWith('data:')) {
      data.push(line.slice('data:'.length).trimStart());
    }
  }
  if (data.length === 0) return null;
  return { event, data: data.join('\n') };
}

export async function runAgentStream(
  workflowId: string,
  input: AgentRequest,
  handlers: AgentStreamHandlers = {},
): Promise<AgentResponse> {
  const response = await fetch(`/api/workflows/${workflowId}/agent`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(input),
  });
  if (!response.ok) throw await apiErrorFromResponse(response);
  if (!response.body) throw new Error('Agent 流不可用');

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let finished: AgentResponse | null = null;
  const stagedOps: AgentOp[] = [];

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer = (
      buffer + decoder.decode(value, { stream: true })
    ).replace(/\r\n/g, '\n');

    let boundary = buffer.indexOf('\n\n');
    while (boundary >= 0) {
      const block = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const frame = parseFrame(block);
      if (frame) {
        if (frame.event === 'agent_op') {
          const op = JSON.parse(frame.data) as AgentOp;
          stagedOps.push(op);
          handlers.onOp?.(op);
        } else if (frame.event === 'agent_finished') {
          finished = JSON.parse(frame.data) as AgentResponse;
        }
      }
      boundary = buffer.indexOf('\n\n');
    }
  }

  if (!finished) throw new Error('Agent 流意外中断');
  if ((finished.ops ?? []).length !== stagedOps.length) {
    throw new Error('Agent 操作流不完整');
  }
  return finished;
}
