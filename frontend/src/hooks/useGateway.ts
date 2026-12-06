import { useEffect } from 'react';
import { gateway } from '../api/gateway';
import { useStudioStore } from '../stores/studioStore';

export function useGateway() {
  const setGatewayStatus = useStudioStore((state) => state.setGatewayStatus);
  const ingestEvent = useStudioStore((state) => state.ingestEvent);
  const addLog = useStudioStore((state) => state.addLog);

  useEffect(() => {
    const unsubscribeStatus = gateway.onStatus(setGatewayStatus);
    const unsubscribeEvents = gateway.onEvent((event) => {
      ingestEvent(event);
    });
    gateway.connect();
    const onError = (event: ErrorEvent) => addLog(event.message, 'error');
    window.addEventListener('error', onError);
    return () => {
      unsubscribeStatus();
      unsubscribeEvents();
      window.removeEventListener('error', onError);
      gateway.close();
    };
  }, [addLog, ingestEvent, setGatewayStatus]);
}
