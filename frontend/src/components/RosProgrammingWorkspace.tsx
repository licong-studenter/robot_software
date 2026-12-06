import { Braces, Columns2, FolderPlus, Network } from 'lucide-react';
import { useStudioStore } from '../stores/studioStore';
import { CodePane } from './CodePane';
import { GraphWorkspace } from './GraphWorkspace';

export function RosProgrammingWorkspace() {
  const mode = useStudioStore((state) => state.graphViewMode);
  const setMode = useStudioStore((state) => state.setGraphViewMode);
  const language = useStudioStore((state) => state.codeLanguage);
  const setLanguage = useStudioStore((state) => state.setCodeLanguage);
  const setProjectWizardOpen = useStudioStore((state) => state.setProjectWizardOpen);
  return (
    <section className="ros-programming">
      <div className="programming-switchbar">
        <div className="segmented compact">
          <button className={mode === 'graph' ? 'active' : ''} onClick={() => setMode('graph')}><Network size={13} />仅图</button>
          <button className={mode === 'split' ? 'active' : ''} onClick={() => setMode('split')}><Columns2 size={13} />分屏</button>
          <button className={mode === 'code' ? 'active' : ''} onClick={() => setMode('code')}><Braces size={13} />仅代码</button>
        </div>
        <div className="programming-right">
          <button className="ghost-button project-create-button" onClick={() => setProjectWizardOpen(true)}>
            <FolderPlus size={13} />新建项目
          </button>
          <div className="language-switch">
            <span>生成语言</span>
            <button className={language === 'python' ? 'active' : ''} onClick={() => setLanguage('python')}>Python</button>
            <button className={language === 'cpp' ? 'active' : ''} onClick={() => setLanguage('cpp')}>C++</button>
          </div>
        </div>
      </div>
      <div className={`programming-content ${mode}`}>
        {mode !== 'code' && <div className="programming-graph"><GraphWorkspace /></div>}
        {mode !== 'graph' && <CodePane />}
      </div>
    </section>
  );
}
