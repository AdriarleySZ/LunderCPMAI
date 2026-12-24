/* Entrega o token da sessão aos outros scripts (vem numa <meta>, para a página não precisar de script inline). */
window.LUNDERCODE = { token: (document.querySelector('meta[name="lundercode-token"]') || {}).content || '' };

// PWA local: permite instalar o LunderCode One na tela inicial do Android.
if ('serviceWorker' in navigator && location.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(location.hostname)) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
}
