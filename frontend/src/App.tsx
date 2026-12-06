import { Box, Cpu, TerminalSquare, Workflow } from 'lucide-react';
import { useEffect } from 'react';
import { gateway } from './api/gateway';
import { AIDock } from './components/AIDock';
import { BottomDock } from './components/BottomDock';
import { CommandWorkspace } from './components/CommandWorkspace';
import { LeftDock } from './components/LeftDock';
import { ProjectWizard } from './components/ProjectWizard';
import { RosProgrammingWorkspace } from './components/RosProgrammingWorkspace';
import { SimPanel } from './components/SimPanel';
import { StatusBar } from './components/StatusBar';
import { TitleBar } from './components/TitleBar';
import { TrainPanel } from './components/TrainPanel';
import { useGateway } from './hooks/useGateway';
import { useStudioStore } from './stores/studioStore';
import type { ModuleId, ProjectRecord } from './types';

export function App() {
  useGateway();
  const module = useStudioStore((state) => state.module);
  const setModule = useStudioStore((state) => state.setModule);
  const setSim = useStudioStore((state) => state.setSim);
  const setRosSnapshot = useStudioStore((state) => state.setRosSnapshot);
  const setCurrentProject = useStudioStore((state) => state.setCurrentProject);
  const currentProject = useStudioStore((state) => state.currentProject);
  const hydrateProjectGraphs = useStudioStore((state) => state.hydrateProjectGraphs);
  const openWorkspaceFile = useStudioStore((state) => state.openWorkspaceFile);
  const gatewayStatus = useStudioStore((state) => state.gatewayStatus);
  const leftOpen = useStudioStore((state) => state.leftOpen);
  const rightOpen = useStudioStore((state) => state.rightOpen);
  const leftWidth = useStudioStore((state) => state.leftWidth);
  const rightWidth = useStudioStore((state) => state.rightWidth);
  const setLeftWidth = useStudioStore((state) => state.setLeftWidth);
  const setRightWidth = useStudioStore((state) => state.setRightWidth);
  const projectPath = currentProject?.path ?? '';
  const projectExists = currentProject?.exists ?? false;
  const projectLanguage = currentProject?.language;
  const applicationPackage = currentProject?.packages.find((item) => item.role === 'application')?.name;

  useEffect(() => {
    if (gatewayStatus !== 'connected') return;
    let cancelled = false;
    const bootstrap = async () => {
      try {
        await gateway.request('ros.start', {}, 15000);
        const snapshot = await gateway.request('ros.graph.snapshot');
        if (!cancelled) setRosSnapshot(snapshot as never);
      } catch {
        // Offline editing remains available.
      }
      try {
        const sim = await gateway.request('sim.load', { modelId: 'pendulum' });
        if (!cancelled) setSim(sim as never);
      } catch {
        // Simulation loads on demand.
      }
      try {
        const project = await gateway.request<ProjectRecord | null>('workspace.current', {}, 60000);
        if (!cancelled) setCurrentProject(project);
      } catch {
        // Project creation remains available when no workspace is open.
      }
    };
    void bootstrap();
    return () => { cancelled = true; };
  }, [gatewayStatus, setCurrentProject, setRosSnapshot, setSim]);

  useEffect(() => {
    if (gatewayStatus !== 'connected') return;
    if (!projectExists) {
      hydrateProjectGraphs(
        { version: 1, name: 'robotstudio_application', nodes: [], edges: [] },
        { version: 1, name: 'robotstudio_training', nodes: [], edges: [] },
      );
      return;
    }
    let cancelled = false;
    const loadGraphs = async () => {
      try {
        const [ros, train] = await Promise.all([
          gateway.request<{ graph: Record<string, unknown> }>('workspace.graph.load', {
            kind: 'ros',
            path: projectPath,
          }, 60000),
          gateway.request<{ graph: Record<string, unknown> }>('workspace.graph.load', {
            kind: 'train',
            path: projectPath,
          }, 60000),
        ]);
        if (cancelled) return;
        hydrateProjectGraphs(ros.graph, train.graph);
        if (applicationPackage) {
          const relative = projectLanguage === 'cpp'
            ? 'src/graph_node.cpp'
            : `${applicationPackage}/graph_node.py`;
          try {
            const file = await gateway.request<{ path: string; content: string; language: string }>('workspace.readFile', {
              path: `${projectPath}\\src\\${applicationPackage}\\${relative.replaceAll('/', '\\')}`,
            }, 30000);
            if (!cancelled) openWorkspaceFile({ ...file, relative });
          } catch {
            // A project is allowed to exist before graph code is generated.
          }
        }
      } catch (error) {
        if (!cancelled) {
          useStudioStore.getState().setGraphSyncStatus('error');
          useStudioStore.getState().addLog(`项目图加载失败：${(error as Error).message}`, 'error');
        }
      }
    };
    void loadGraphs();
    return () => { cancelled = true; };
  }, [applicationPackage, gatewayStatus, hydrateProjectGraphs, openWorkspaceFile, projectExists, projectLanguage, projectPath]);

  const startResize = (side: 'left' | 'right', event: React.PointerEvent) => {
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = side === 'left' ? leftWidth : rightWidth;
    const move = (moveEvent: PointerEvent) => {
      const delta = moveEvent.clientX - startX;
      if (side === 'left') setLeftWidth(startWidth + delta);
      else setRightWidth(startWidth - delta);
    };
    const up = () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };

  const centerTab = (id: ModuleId, label: string, icon: typeof Workflow) => {
    const Icon = icon;
    return (
      <button className={module === id ? 'active' : ''} onClick={() => setModule(id)}>
        <Icon size={14} />{label}
      </button>
    );
  };

  return (
    <div className="app-shell">
      <TitleBar />
      <div className="app-body three-column-shell">
        <LeftDock />
        {leftOpen && <div className="dock-resizer left" onPointerDown={(event) => startResize('left', event)} />}
        <main className="center-area">
          <nav className="center-tabs">
            {centerTab('graph', 'ROS 2 编程', Workflow)}
            {centerTab('commands', '命令', TerminalSquare)}
            {centerTab('sim', '仿真', Box)}
            {centerTab('train', '训练', Cpu)}
          </nav>
          <div className="center-content">
            {module === 'graph' && <RosProgrammingWorkspace />}
            {module === 'commands' && <CommandWorkspace />}
            {module === 'sim' && <SimPanel />}
            {module === 'train' && <TrainPanel />}
          </div>
          <BottomDock />
        </main>
        {rightOpen && <div className="dock-resizer right" onPointerDown={(event) => startResize('right', event)} />}
        <AIDock />
      </div>
      <StatusBar />
      <ProjectWizard />
    </div>
  );
}
