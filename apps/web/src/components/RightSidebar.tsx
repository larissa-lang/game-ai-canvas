import { useState } from 'react';
import { AgentPanel } from './AgentPanel';
import { ConfigSidebar } from './ConfigSidebar';
import { RunPanel } from './RunPanel';

export function RightSidebar() {
  const [tab, setTab] = useState<'config' | 'run' | 'agent'>('config');
  return (
    <aside className="right-sidebar">
      <div className="right-sidebar__tabs">
        <button
          className={tab === 'config' ? 'is-active' : undefined}
          onClick={() => setTab('config')}
        >
          参数
        </button>
        <button
          className={tab === 'run' ? 'is-active' : undefined}
          onClick={() => setTab('run')}
        >
          运行
        </button>
        <button
          className={tab === 'agent' ? 'is-active' : undefined}
          onClick={() => setTab('agent')}
        >
          Agent
        </button>
      </div>
      <div className="right-sidebar__body">
        <div className="right-sidebar__panel" hidden={tab !== 'config'}>
          <ConfigSidebar />
        </div>
        <div className="right-sidebar__panel" hidden={tab !== 'run'}>
          <RunPanel />
        </div>
        <div className="right-sidebar__panel" hidden={tab !== 'agent'}>
          <AgentPanel />
        </div>
      </div>
    </aside>
  );
}
