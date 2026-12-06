import {
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Folder,
  FolderOpen,
  Layers3,
  LoaderCircle,
  Package,
  X,
} from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { gateway } from '../api/gateway';
import {
  DEFAULT_PROJECT_PARENT,
  buildProjectRequest,
  projectPackages,
  projectTargetPath,
  validateProjectDraft,
} from '../lib/projectWizard';
import { useStudioStore } from '../stores/studioStore';
import type { ProjectLanguage, ProjectMode, ProjectRecord } from '../types';

type CreationStage = 'idle' | 'creating' | 'building' | 'success' | 'failed' | 'skipped';

const steps = ['模板', '位置', '信息', '创建'];

export function ProjectWizard() {
  const open = useStudioStore((state) => state.projectWizardOpen);
  const setOpen = useStudioStore((state) => state.setProjectWizardOpen);
  const setCurrentProject = useStudioStore((state) => state.setCurrentProject);
  const setLeftDockTab = useStudioStore((state) => state.setLeftDockTab);
  const closeWorkspaceFile = useStudioStore((state) => state.closeWorkspaceFile);
  const addLog = useStudioStore((state) => state.addLog);
  const [step, setStep] = useState(0);
  const [mode, setMode] = useState<ProjectMode>('full');
  const [language, setLanguage] = useState<ProjectLanguage>('python');
  const [parentPath, setParentPath] = useState(DEFAULT_PROJECT_PARENT);
  const [projectName, setProjectName] = useState('my_robot');
  const [description, setDescription] = useState('');
  const [maintainer, setMaintainer] = useState('RobotStudio');
  const [maintainerEmail, setMaintainerEmail] = useState('robotstudio@example.com');
  const [license, setLicense] = useState('Apache-2.0');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [project, setProject] = useState<ProjectRecord | null>(null);
  const [stage, setStage] = useState<CreationStage>('idle');
  const [buildProcessId, setBuildProcessId] = useState<string | null>(null);
  const [buildLines, setBuildLines] = useState<string[]>([]);

  const validationErrors = useMemo(
    () => validateProjectDraft(parentPath, projectName, mode, language),
    [language, mode, parentPath, projectName],
  );
  const packages = useMemo(() => projectPackages(projectName, mode), [mode, projectName]);
  const targetPath = projectTargetPath(parentPath, projectName);

  useEffect(() => {
    if (!open) return;
    setStep(0);
    setBusy(false);
    setError('');
    setProject(null);
    setStage('idle');
    setBuildProcessId(null);
    setBuildLines([]);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !busy) setOpen(false);
    };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [busy, open, setOpen]);

  useEffect(() => {
    if (!buildProcessId || !open) return;
    let disposed = false;
    let timer = 0;
    const poll = async () => {
      try {
        const [processes, logs] = await Promise.all([
          gateway.request<{ id: string; running: boolean; exitCode: number | null }[]>('process.list'),
          gateway.request<{ lines: string[] }>('process.logs', { processId: buildProcessId, tail: 180 }),
        ]);
        if (disposed) return;
        setBuildLines(logs.lines);
        const active = processes.find((item) => item.id === buildProcessId);
        if (active && !active.running) {
          setBusy(false);
          if (active.exitCode === 0) {
            setStage('success');
            addLog(`ROS 项目构建完成：${targetPath}`, 'success');
          } else {
            setStage('failed');
            setError(`colcon build 失败，退出码 ${active.exitCode ?? 'unknown'}。项目文件已保留。`);
          }
          return;
        }
      } catch (pollError) {
        if (!disposed) {
          setError(`读取构建状态失败：${(pollError as Error).message}`);
        }
      }
      if (!disposed) timer = window.setTimeout(poll, 700);
    };
    void poll();
    return () => {
      disposed = true;
      window.clearTimeout(timer);
    };
  }, [addLog, buildProcessId, open, targetPath]);

  if (!open) return null;

  const chooseDirectory = async () => {
    const selected = await window.robotstudioDialog?.selectDirectory({
      defaultPath: parentPath,
      title: '选择 ROS 项目保存目录',
    });
    if (selected) setParentPath(selected);
  };

  const startBuild = async (created: ProjectRecord) => {
    setStage('building');
    setBuildLines(['启动 colcon build --symlink-install ...']);
    try {
      const process = await gateway.request<{ id: string }>('build.colcon', {
        workspace: created.path,
      }, 30000);
      setBuildProcessId(process.id);
      addLog(`开始构建 ROS 项目：${created.path}`, 'process');
    } catch (buildError) {
      setBusy(false);
      setStage('failed');
      setError(`无法启动 colcon build：${(buildError as Error).message}`);
    }
  };

  const createProject = async () => {
    if (validationErrors.length) {
      setError(validationErrors[0]);
      return;
    }
    setBusy(true);
    setError('');
    setStage('creating');
    try {
      const request = buildProjectRequest(parentPath, projectName, mode, language, {
        description,
        maintainer,
        maintainerEmail,
        license,
      });
      const created = await gateway.request<ProjectRecord>('workspace.create', {
        ...request,
      }, 120000);
      setProject(created);
      setCurrentProject(created);
      setLeftDockTab('project');
      closeWorkspaceFile();
      addLog(`ROS 项目已创建：${created.path}`, 'success');
      if (created.mode === 'skeleton' || created.packages.length === 0) {
        setStage('skipped');
        setBusy(false);
        addLog('基础目录模式没有 ROS 包，已跳过自动构建。', 'info');
      } else {
        await startBuild(created);
      }
    } catch (createError) {
      setBusy(false);
      setStage('failed');
      setError((createError as Error).message);
      addLog(`ROS 项目创建失败：${(createError as Error).message}`, 'error');
    }
  };

  const retryBuild = async () => {
    if (!project) return;
    setBusy(true);
    setError('');
    setBuildLines([]);
    await startBuild(project);
  };

  const nextDisabled = (step === 0 && !['full', 'skeleton'].includes(mode))
    || (step === 1 && validationErrors.length > 0)
    || busy;

  return (
    <div className="project-wizard-backdrop" role="presentation">
      <section className="project-wizard" role="dialog" aria-modal="true" aria-labelledby="project-wizard-title">
        <header className="project-wizard-head">
          <div>
            <span className="panel-kicker">ROS 2 项目创建向导</span>
            <h2 id="project-wizard-title">从标准结构开始构建机器人项目</h2>
          </div>
          <button className="icon-button" onClick={() => !busy && setOpen(false)} disabled={busy} aria-label="关闭向导">
            <X size={17} />
          </button>
        </header>

        <div className="wizard-steps" aria-label="创建步骤">
          {steps.map((label, index) => (
            <div key={label} className={`wizard-step ${index === step ? 'active' : ''} ${index < step ? 'complete' : ''}`}>
              <span>{index < step ? <Check size={12} /> : index + 1}</span>
              <strong>{label}</strong>
            </div>
          ))}
        </div>

        <div className="project-wizard-body">
          {step === 0 && (
            <div className="wizard-page">
              <div className="wizard-page-title">
                <Layers3 size={20} />
                <div><strong>选择项目模板</strong><small>完整项目使用 ROS 官方 ament_cmake / ament_python 构建类型。</small></div>
              </div>
              <div className="template-grid">
                <button className={`template-card ${mode === 'full' ? 'active' : ''}`} onClick={() => setMode('full')}>
                  <span className="template-icon"><Package size={22} /></span>
                  <strong>完整机器人项目</strong>
                  <p>生成 description、bringup、application 三个标准包，包含移动底盘 URDF、launch、RViz、world、配置和空白应用包。</p>
                  <small>推荐 · 自动构建</small>
                </button>
                <button className={`template-card ${mode === 'skeleton' ? 'active' : ''}`} onClick={() => setMode('skeleton')}>
                  <span className="template-icon"><Folder size={22} /></span>
                  <strong>仅基础目录</strong>
                  <p>只创建 src、build、install、log、urdf、config、launch、worlds、meshes 和 scripts 等目录与基础说明文件。</p>
                  <small>不安装包 · 跳过构建</small>
                </button>
              </div>
              {mode === 'full' && (
                <>
                  <div className="wizard-inline-choice">
                    <span>应用包语言</span>
                    <div className="segmented">
                      <button className={language === 'python' ? 'active' : ''} onClick={() => setLanguage('python')}>Python · ament_python</button>
                      <button className={language === 'cpp' ? 'active' : ''} onClick={() => setLanguage('cpp')}>C++ · ament_cmake</button>
                    </div>
                  </div>
                  {language === 'cpp' && (
                    <div className="wizard-note">C++ 应用包需要 MSVC Build Tools。若环境未配置，项目文件仍会完整生成，但自动构建会失败并保留构建日志。</div>
                  )}
                </>
              )}
            </div>
          )}

          {step === 1 && (
            <div className="wizard-page">
              <div className="wizard-page-title">
                <FolderOpen size={20} />
                <div><strong>选择位置和名称</strong><small>目标目录必须不存在或为空，RobotStudio 不会覆盖已有文件。</small></div>
              </div>
              <label className="field">
                <span>保存目录</span>
                <div className="wizard-path-field">
                  <input value={parentPath} onChange={(event) => setParentPath(event.target.value)} placeholder={DEFAULT_PROJECT_PARENT} />
                  <button className="ghost-button" onClick={() => void chooseDirectory()} type="button">选择目录</button>
                </div>
              </label>
              <label className="field">
                <span>项目名称</span>
                <input value={projectName} onChange={(event) => setProjectName(event.target.value)} placeholder="my_robot" autoFocus />
              </label>
              <div className="wizard-path-preview">
                <span>最终路径</span>
                <code>{targetPath || '请选择目录并输入项目名称'}</code>
              </div>
              {validationErrors.length > 0 && (
                <div className="wizard-error">{validationErrors[0]}</div>
              )}
            </div>
          )}

          {step === 2 && (
            <div className="wizard-page">
              <div className="wizard-page-title">
                <Package size={20} />
                <div><strong>{mode === 'full' ? '项目元数据' : '基础目录预览'}</strong><small>{mode === 'full' ? '这些信息会写入包清单、README 和应用节点。' : '基础模式不会创建 ROS 包。'}</small></div>
              </div>
              {mode === 'full' ? (
                <>
                  <label className="field"><span>项目描述</span><input value={description} onChange={(event) => setDescription(event.target.value)} placeholder={`${projectName} ROS 2 robot project`} /></label>
                  <div className="wizard-field-grid">
                    <label className="field"><span>维护者</span><input value={maintainer} onChange={(event) => setMaintainer(event.target.value)} /></label>
                    <label className="field"><span>维护者邮箱</span><input value={maintainerEmail} onChange={(event) => setMaintainerEmail(event.target.value)} /></label>
                  </div>
                  <label className="field"><span>许可证</span><input value={license} onChange={(event) => setLicense(event.target.value)} placeholder="Apache-2.0" /></label>
                  <div className="wizard-package-list">
                    {packages.map((packageName, index) => (
                      <div key={packageName}>
                        <span>{index === 0 ? 'ament_cmake' : index === 1 ? 'ament_cmake' : language === 'python' ? 'ament_python' : 'ament_cmake'}</span>
                        <strong>{packageName}</strong>
                        <small>{index === 0 ? 'description' : index === 1 ? 'bringup' : 'application'}</small>
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <div className="skeleton-preview">
                  {['src', 'build', 'install', 'log', 'urdf', 'config', 'launch', 'worlds', 'meshes', 'scripts'].map((directory) => (
                    <span key={directory}><Folder size={14} />{directory}</span>
                  ))}
                </div>
              )}
            </div>
          )}

          {step === 3 && (
            <div className="wizard-page wizard-review">
              <div className="wizard-page-title">
                {stage === 'success' || stage === 'skipped' ? <CheckCircle2 size={20} /> : <Layers3 size={20} />}
                <div>
                  <strong>{stage === 'success' ? '项目创建并构建完成' : stage === 'skipped' ? '基础目录创建完成' : stage === 'failed' ? '项目操作未完成' : '确认创建项目'}</strong>
                  <small>{targetPath}</small>
                </div>
              </div>
              <div className="wizard-summary-grid">
                <div><span>模板</span><strong>{mode === 'full' ? '完整机器人项目' : '仅基础目录'}</strong></div>
                <div><span>语言</span><strong>{mode === 'full' ? (language === 'python' ? 'Python' : 'C++') : '—'}</strong></div>
                <div><span>包数量</span><strong>{packages.length}</strong></div>
                <div><span>自动构建</span><strong>{mode === 'full' ? '是' : '跳过'}</strong></div>
              </div>
              {packages.length > 0 && (
                <div className="wizard-derived-packages">
                  {packages.map((packageName) => <code key={packageName}>{packageName}</code>)}
                </div>
              )}
              {(stage === 'creating' || stage === 'building') && (
                <div className="wizard-progress">
                  <LoaderCircle size={18} className="spin" />
                  <div>
                    <strong>{stage === 'creating' ? '正在生成项目文件…' : '正在执行 colcon build…'}</strong>
                    <small>{stage === 'building' ? '构建日志会实时显示在下方。' : '正在创建标准包和目录结构。'}</small>
                  </div>
                </div>
              )}
              {buildLines.length > 0 && (
                <pre className="wizard-build-log">{buildLines.slice(-40).join('\n')}</pre>
              )}
              {error && <div className="wizard-error">{error}</div>}
              {(stage === 'success' || stage === 'skipped') && project && (
                <div className="wizard-result">
                  <CheckCircle2 size={16} />
                  <div>
                    <strong>{project.path}</strong>
                    <small>{project.files.length} 个文件 · {project.packages.length} 个 ROS 包</small>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <footer className="project-wizard-footer">
          <button className="ghost-button" onClick={() => step === 0 ? setOpen(false) : setStep(step - 1)} disabled={busy}>
            <ArrowLeft size={14} />{step === 0 ? '取消' : '上一步'}
          </button>
          <div>
            {stage === 'failed' && project && mode === 'full' && (
              <button className="ghost-button" onClick={() => void retryBuild()} disabled={busy}>重试构建</button>
            )}
            {step < 3 ? (
              <button className="primary-button" onClick={() => setStep(step + 1)} disabled={nextDisabled}>
                下一步<ArrowRight size={14} />
              </button>
            ) : stage === 'idle' || stage === 'failed' && !project ? (
              <button className="primary-button" onClick={() => void createProject()} disabled={busy || validationErrors.length > 0}>
                {busy ? <LoaderCircle size={14} className="spin" /> : <Check size={14} />}创建项目
              </button>
            ) : stage === 'success' || stage === 'skipped' || project ? (
              <button className="primary-button" onClick={() => setOpen(false)} disabled={busy}>完成</button>
            ) : null}
          </div>
        </footer>
      </section>
    </div>
  );
}
