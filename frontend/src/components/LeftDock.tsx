import { Box, FolderKanban, Library, Settings2 } from 'lucide-react';
import { useStudioStore } from '../stores/studioStore';
import { EnvironmentDock } from './EnvironmentDock';
import { ExtensionDock } from './ExtensionDock';
import { ModelDock } from './ModelDock';
import { ProjectDock } from './ProjectDock';

export function LeftDock() {
  const tab = useStudioStore((state) => state.leftDockTab);
  const setTab = useStudioStore((state) => state.setLeftDockTab);
  const open = useStudioStore((state) => state.leftOpen);
  const width = useStudioStore((state) => state.leftWidth);
  if (!open) return null;
  return (
    <aside className="left-dock" style={{ width }}>
      <div className="left-dock-tabs">
        <button className={tab === 'project' ? 'active' : ''} onClick={() => setTab('project')}><FolderKanban size={14} />项目</button>
        <button className={tab === 'models' ? 'active' : ''} onClick={() => setTab('models')}><Library size={14} />模型</button>
        <button className={tab === 'extensions' ? 'active' : ''} onClick={() => setTab('extensions')}><Box size={14} />扩展</button>
        <button className={tab === 'environment' ? 'active' : ''} onClick={() => setTab('environment')}><Settings2 size={14} />环境</button>
      </div>
      <div className="left-dock-content">
        {tab === 'project' && <ProjectDock />}
        {tab === 'models' && <ModelDock />}
        {tab === 'extensions' && <ExtensionDock />}
        {tab === 'environment' && <EnvironmentDock />}
      </div>
    </aside>
  );
}
