import { useState } from 'react';
import { ConfigSidebar } from './ConfigSidebar';
import { RunPanel } from './RunPanel';

export function RightSidebar() {
  const [tab, setTab] = useState<'config' | 'run'>('config');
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
      </div>
      <div className="right-sidebar__body">
        {tab === 'config' ? <ConfigSidebar /> : <RunPanel />}
      </div>
    </aside>
  );
}
