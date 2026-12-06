import {
  Box,
  ChevronDown,
  ChevronRight,
  FileCode2,
  FileJson2,
  FileText,
  Folder,
  FolderOpen,
  FolderPlus,
  Hammer,
  LoaderCircle,
  Package,
  RefreshCw,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { gateway } from '../api/gateway';
import { useStudioStore } from '../stores/studioStore';
import type { ProjectRecord, ProjectTreeEntry, ProjectTreeResponse, WorkspaceFile } from '../types';

export function ProjectDock() {
  const gatewayStatus = useStudioStore((state) => state.gatewayStatus);
  const currentProject = useStudioStore((state) => state.currentProject);
  const setCurrentProject = useStudioStore((state) => state.setCurrentProject);
  const setWizardOpen = useStudioStore((state) => state.setProjectWizardOpen);
  const openWorkspaceFile = useStudioStore((state) => state.openWorkspaceFile);
  const setBottomTab = useStudioStore((state) => state.setBottomTab);
  const setModule = useStudioStore((state) => state.setModule);
  const addLog = useStudioStore((state) => state.addLog);
  const projectRevision = useStudioStore((state) => state.projectRevision);
  const [tree, setTree] = useState<ProjectTreeResponse | null>(null);
  const [busy, setBusy] = useState(false);

  const loadTree = async (project: ProjectRecord) => {
    if (!project.exists) {
      setTree(null);
      return;
    }
    const result = await gateway.request<ProjectTreeResponse>('workspace.tree', { path: project.path }, 60000);
    setTree(result);
  };

  const refresh = async (silent = false) => {
    if (!silent) setBusy(true);
    try {
      const project = await gateway.request<ProjectRecord | null>('workspace.current', {}, 60000);
      setCurrentProject(project);
      if (project?.exists) await loadTree(project);
      else setTree(null);
    } catch (error) {
      addLog(`项目读取失败：${(error as Error).message}`, 'error');
    } finally {
      if (!silent) setBusy(false);
    }
  };

  useEffect(() => {
    if (gatewayStatus === 'connected') void refresh(true);
  }, [gatewayStatus]);

  useEffect(() => {
    if (gatewayStatus !== 'connected' || !currentProject?.exists) return;
    void loadTree(currentProject).catch((error) => {
      addLog(`项目文件树刷新失败：${(error as Error).message}`, 'error');
    });
  }, [currentProject?.path, projectRevision]);

  useEffect(() => {
    if (gatewayStatus === 'connected' && projectRevision > 0) void refresh(true);
  }, [projectRevision]);

  const openExisting = async () => {
    const selected = await window.robotstudioDialog?.selectDirectory({
      title: '打开 ROS 2 工作区',
      defaultPath: currentProject?.path,
    });
    if (!selected) return;
    setBusy(true);
    try {
      await gateway.request('workspace.open', { path: selected }, 60000);
      await refresh(true);
      addLog(`已打开 ROS 工作区：${selected}`, 'success');
    } catch (error) {
      addLog(`打开工作区失败：${(error as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const openFile = async (entry: ProjectTreeEntry) => {
    if (!currentProject || entry.type !== 'file' || !entry.language) return;
    setBusy(true);
    try {
      const path = `${currentProject.path}\\${entry.relative.replaceAll('/', '\\')}`;
      const file = await gateway.request<{ path: string; content: string; language: string }>(
        'workspace.readFile',
        { path },
        60000,
      );
      const workspaceFile: WorkspaceFile = {
        ...file,
        relative: entry.relative,
        language: entry.language || file.language,
      };
      openWorkspaceFile(workspaceFile);
      setModule('graph');
    } catch (error) {
      addLog(`文件打开失败：${(error as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const build = async () => {
    if (!currentProject) return;
    if (currentProject.packages.length === 0) {
      addLog('当前项目没有 ROS 包，请先在 src 下创建包。', 'info');
      return;
    }
    setBusy(true);
    try {
      const process = await gateway.request<{ id: string }>('build.colcon', {
        workspace: currentProject.path,
      }, 30000);
      addLog(`已启动项目构建：${process.id}`, 'process');
      setBottomTab('logs');
    } catch (error) {
      addLog(`项目构建启动失败：${(error as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="project-dock">
      <div className="dock-title-row">
        <div><span>ROS 项目</span><small>{currentProject ? (currentProject.exists ? '已打开' : '路径失效') : '未打开'}</small></div>
        <button onClick={() => void refresh()} title="刷新项目">
          <RefreshCw size={13} className={busy ? 'spin' : ''} />
        </button>
      </div>

      {!currentProject && (
        <div className="project-empty">
          <div className="project-empty-icon"><FolderPlus size={24} /></div>
          <strong>创建第一个 ROS 项目</strong>
          <p>使用标准 ament_cmake 和 ament_python 包，或只建立基础目录骨架。</p>
          <button className="primary-button full" onClick={() => setWizardOpen(true)}>
            <FolderPlus size={14} />新建 ROS 项目
          </button>
          <button className="ghost-button full" onClick={() => void openExisting()}>
            <FolderOpen size={14} />打开已有工作区
          </button>
        </div>
      )}

      {currentProject && (
        <>
          <div className="project-identity">
            <div className="project-avatar"><Box size={17} /></div>
            <div>
              <strong>{currentProject.name}</strong>
              <small title={currentProject.path}>{currentProject.path}</small>
            </div>
            <span>{currentProject.mode === 'full' ? '完整' : '骨架'}</span>
          </div>
          <div className="project-actions">
            <button className="primary-button small" onClick={() => setWizardOpen(true)}><FolderPlus size={12} />新建</button>
            <button className="ghost-button" onClick={() => void openExisting()}><FolderOpen size={12} />打开</button>
            <button className="ghost-button" onClick={() => void build()}><Hammer size={12} />构建</button>
          </div>

          <div className="project-package-list">
            {currentProject.packages.map((packageInfo) => (
              <div key={packageInfo.name}>
                <Package size={13} />
                <div><strong>{packageInfo.name}</strong><small>{packageInfo.buildType} · {packageInfo.role}</small></div>
              </div>
            ))}
            {currentProject.packages.length === 0 && (
              <div className="project-no-packages"><Package size={13} /><span>尚无 ROS 包</span></div>
            )}
          </div>

          <div className="project-tree-head">
            <span>项目文件</span>
            <small>{currentProject.files.length} 个文件</small>
            {window.robotstudioShell && (
              <button title="打开项目目录" onClick={() => void window.robotstudioShell?.openPath(currentProject.path)}>
                <FolderOpen size={13} />
              </button>
            )}
          </div>
          <div className="project-tree">
            {busy && !tree && <div className="project-tree-loading"><LoaderCircle className="spin" size={15} />读取项目文件…</div>}
            {tree?.entries.map((entry) => (
              <ProjectTreeNode key={entry.relative} entry={entry} onOpen={openFile} />
            ))}
            {tree && tree.entries.length === 0 && <div className="project-tree-loading">项目目录为空</div>}
          </div>
        </>
      )}
    </div>
  );
}

function ProjectTreeNode({ entry, onOpen, depth = 0 }: { entry: ProjectTreeEntry; onOpen: (entry: ProjectTreeEntry) => void; depth?: number }) {
  const [expanded, setExpanded] = useState(depth < 2 || entry.name === 'src');
  const isDirectory = entry.type === 'directory';
  const Icon = isDirectory
    ? expanded ? FolderOpen : Folder
    : entry.language === 'json'
      ? FileJson2
      : entry.language === 'python' || entry.language === 'cpp'
        ? FileCode2
        : FileText;
  return (
    <div className="project-tree-node">
      <button
        className="project-tree-row"
        style={{ paddingLeft: `${8 + depth * 14}px` }}
        onClick={() => isDirectory ? setExpanded((value) => !value) : void onOpen(entry)}
        title={entry.relative}
      >
        {isDirectory ? (expanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />) : <span className="tree-spacer" />}
        <Icon size={13} className={isDirectory ? 'folder' : `file-${entry.language ?? 'text'}`} />
        <span>{entry.name}</span>
        {!isDirectory && entry.size !== undefined && <small>{formatSize(entry.size)}</small>}
      </button>
      {isDirectory && expanded && entry.children?.map((child) => (
        <ProjectTreeNode key={child.relative} entry={child} onOpen={onOpen} depth={depth + 1} />
      ))}
    </div>
  );
}

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
