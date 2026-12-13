import type { RunEvent } from './types';

const EVENT_TYPES = [
  'run_started',
  'node_queued',
  'node_started',
  'node_log',
  'node_succeeded',
  'node_failed',
  'node_skipped',
  'run_finished',
] as const;

export function subscribeRunEvents(
  runId: string,
  lastSeq: number,
  onEvent: (event: RunEvent) => void,
  onError?: (event: Event) => void,
): () => void {
  const source = new EventSource(
    `/api/runs/${runId}/events?lastEventId=${encodeURIComponent(String(lastSeq))}`,
  );
  for (const type of EVENT_TYPES) {
    source.addEventListener(type, (raw) => {
      const message = raw as MessageEvent<string>;
      const event = JSON.parse(message.data) as RunEvent;
      onEvent(event);
      if (event.type === 'run_finished') source.close();
    });
  }
  source.onerror = (event) => onError?.(event);
  return () => source.close();
}
