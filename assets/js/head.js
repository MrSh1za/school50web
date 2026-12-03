(() => {
  const root = document.documentElement;
  root.classList.add('js');

  function alertIsOff(id, until) {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const day = String(now.getDate()).padStart(2, '0');
    if (until && until < `${now.getFullYear()}-${month}-${day}`) return true;
    try {
      return localStorage.getItem(`alert-hidden:${id}`) === '1';
    } catch (error) {
      return false;
    }
  }

  if (root.dataset.alert && alertIsOff(root.dataset.alert, root.dataset.until)) {
    root.classList.add('alert-off');
  }
  if (location.protocol !== 'file:') return;
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = document.currentScript.src.replace('js/head.js', 'css/fonts-offline.css');
  document.head.append(link);
})();
