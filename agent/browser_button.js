// Add an isolated in-page control that lets the user approve a learned workflow.
(() => {
  // Create or remove the workflow button without changing the site's page content.
  function setOffer(name) {
    let host = document.getElementById('__agent_offer');
    if (!name) { if (host) host.remove(); return; }
    if (!host) {
      host = document.createElement('div');
      host.id = '__agent_offer';
      host.style.cssText = 'position:fixed;right:16px;bottom:16px;z-index:2147483647';
      host.attachShadow({mode:'open'});
      (document.documentElement || document.body).appendChild(host);
    }
    const root = host.shadowRoot;
    root.innerHTML = '<button style="all:initial;cursor:pointer;background:#166534;color:white;font:600 14px Arial;padding:12px 16px;border-radius:8px;box-shadow:0 3px 12px #0005">Automate</button>';
    root.querySelector('button').addEventListener('click', async () => {
      const button = root.querySelector('button');
      button.disabled = true; button.textContent = 'Working…';
      try {
        await window.pyAutomate(name);
      } finally { setOffer(null); }
    });
  }
  // Expose the display hook that Python calls when Gemini recognizes the workflow.
  window.__agentSetOffer = setOffer;
})();
