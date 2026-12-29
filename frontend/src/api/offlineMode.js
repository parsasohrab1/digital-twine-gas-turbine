export function isOfflineReplay() {
  if (typeof window === 'undefined') return false;
  if (!['localhost','127.0.0.1'].includes(window.location.hostname) || window.location.port !== '5192') return false;
  const value = new URLSearchParams(window.location.search).get('offline');
  try {
    if (value === '1') window.sessionStorage.setItem('sgt400-offline', '1');
    if (value === '0') window.sessionStorage.removeItem('sgt400-offline');
    return window.sessionStorage.getItem('sgt400-offline') === '1';
  } catch { return value === '1'; }
}
