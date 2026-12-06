import { describe, expect, it } from 'vitest';
import {
  buildProjectRequest,
  projectPackages,
  projectTargetPath,
  validateProjectDraft,
} from './projectWizard';

describe('ROS project wizard', () => {
  it('derives the three official package names', () => {
    expect(projectPackages('demo_robot', 'full')).toEqual([
      'demo_robot_description',
      'demo_robot_bringup',
      'demo_robot_application',
    ]);
    expect(projectPackages('demo_robot', 'skeleton')).toEqual([]);
  });

  it('validates ROS project identifiers', () => {
    expect(validateProjectDraft('C:\\dev\\robotstudio_workspaces', 'demo_robot', 'full', 'python')).toEqual([]);
    expect(validateProjectDraft('C:\\dev\\robotstudio_workspaces', 'Demo-Robot', 'full', 'python')).not.toEqual([]);
  });

  it('builds an ASCII target path and request', () => {
    expect(projectTargetPath('C:\\dev\\robotstudio_workspaces\\', 'demo_robot')).toBe(
      'C:\\dev\\robotstudio_workspaces\\demo_robot',
    );
    const request = buildProjectRequest('C:\\dev', 'demo', 'full', 'cpp', {
      description: '',
      maintainer: '',
      maintainerEmail: '',
      license: '',
    });
    expect(request.language).toBe('cpp');
    expect(request.mode).toBe('full');
  });
});
