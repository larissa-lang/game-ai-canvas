import { Canvas } from './components/Canvas';
import { NodePalette } from './components/NodePalette';
import { Toolbar } from './components/Toolbar';

export default function App() {
  return (
    <div className="app">
      <Toolbar />
      <NodePalette />
      <Canvas />
    </div>
  );
}
