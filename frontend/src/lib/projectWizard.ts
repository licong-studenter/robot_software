import type { ProjectCreateRequest, ProjectLanguage, ProjectMode } from '../types';

export const DEFAULT_PROJECT_PARENT = 'C:\\dev\\robotstudio_workspaces';
export const PROJECT_NAME_PATTERN = /^[a-z][a-z0-9_]*$/;

export function projectPackages(name: string, mode: ProjectMode): string[] {
  if (mode !== 'full' || !PROJECT_NAME_PATTERN.test(name)) return [];
  return [`${name}_description`, `${name}_bringup`, `${name}_application`];
}

export function projectTargetPath(parentPath: string, name: string) {
  const parent = parentPath.trim().replace(/[\\/]+$/, '');
  return parent && name ? `${parent}\\${name}` : '';
}

export function validateProjectDraft(
  parentPath: string,
  projectName: string,
  mode: ProjectMode,
  language: ProjectLanguage,
) {
  const errors: string[] = [];
  if (!parentPath.trim()) errors.push('请选择项目保存目录。');
  if (!projectName.trim()) errors.push('请输入项目名称。');
  else if (!PROJECT_NAME_PATTERN.test(projectName)) {
    errors.push('项目名称必须以小写字母开头，只能包含小写字母、数字和下划线。');
  }
  if (mode === 'full' && !['python', 'cpp'].includes(language)) {
    errors.push('请选择 Python 或 C++ 应用包。');
  }
  return errors;
}

export function buildProjectRequest(
  parentPath: string,
  projectName: string,
  mode: ProjectMode,
  language: ProjectLanguage,
  values: {
    description: string;
    maintainer: string;
    maintainerEmail: string;
    license: string;
  },
): ProjectCreateRequest {
  return {
    parentPath: parentPath.trim(),
    projectName: projectName.trim(),
    mode,
    language: mode === 'skeleton' ? 'python' : language,
    description: values.description.trim() || undefined,
    maintainer: values.maintainer.trim() || undefined,
    maintainerEmail: values.maintainerEmail.trim() || undefined,
    license: values.license.trim() || undefined,
  };
}
