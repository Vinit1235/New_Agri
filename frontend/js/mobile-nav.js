/**
 * Shared mobile bottom navigation bar (shown on <= 768px viewports).
 * Dark-mode aware via [data-theme="dark"] or body.dark-mode.
 */
(function () {
  if (document.getElementById('krishiMobileNav')) return;

  const style = document.createElement('style');
  style.textContent = `
    .krishi-mobile-nav {
      display: none;
      position: fixed;
      bottom: 0; left: 0; right: 0;
      z-index: 1200;
      background: #ffffff;
      border-top: 1px solid rgba(0,0,0,0.08);
      box-shadow: 0 -4px 20px rgba(0,0,0,0.08);
      padding: 6px 4px env(safe-area-inset-bottom, 6px);
      justify-content: space-around;
      align-items: center;
    }
    [data-theme="dark"] .krishi-mobile-nav {
      background: #131420;
      border-top-color: rgba(255,255,255,0.1);
    }
    .krishi-mobile-nav a {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 2px;
      text-decoration: none;
      font-size: 10px;
      font-weight: 600;
      color: #64748b;
      padding: 4px 8px;
      border-radius: 8px;
    }
    .krishi-mobile-nav a.active {
      color: #2E7D32;
    }
    [data-theme="dark"] .krishi-mobile-nav a.active {
      color: #81C784;
    }
    .krishi-mobile-nav i { font-size: 16px; }
    @media (max-width: 768px) {
      .krishi-mobile-nav { display: flex; }
      body { padding-bottom: 64px; }
    }
  `;
  document.head.appendChild(style);

  const page = window.location.pathname.split('/').pop() || 'dashboard.html';
  const items = [
    { href: 'dashboard.html', icon: 'fa-home', label: 'Home' },
    { href: 'crop-health.html', icon: 'fa-satellite', label: 'Health' },
    { href: 'smart-watering.html', icon: 'fa-tint', label: 'Water' },
    { href: 'watershed-wells.html', icon: 'fa-water', label: 'Watershed' },
    { href: 'fields-devices.html', icon: 'fa-microchip', label: 'Devices' },
  ];

  const nav = document.createElement('nav');
  nav.id = 'krishiMobileNav';
  nav.className = 'krishi-mobile-nav';
  nav.innerHTML = items.map(it =>
    `<a href="${it.href}" class="${page === it.href ? 'active' : ''}"><i class="fas ${it.icon}"></i><span>${it.label}</span></a>`
  ).join('');

  document.addEventListener('DOMContentLoaded', () => {
    document.body.appendChild(nav);
  });
})();
