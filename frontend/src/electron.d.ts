export {};

declare global {
  interface Window {
    robotstudioWindow?: {
      minimize(): void;
      toggleMaximize(): Promise<boolean>;
      close(): void;
      isMaximized(): Promise<boolean>;
      onMaximizedChange(callback: (maximized: boolean) => void): () => void;
    };
    robotstudioDialog?: {
      selectDirectory(options?: { defaultPath?: string; title?: string }): Promise<string | null>;
    };
    robotstudioShell?: {
      openPath(path: string): Promise<boolean>;
    };
  }
}
