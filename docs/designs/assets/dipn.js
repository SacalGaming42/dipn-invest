/* =====================================================================
   DIPN Invest — SHARED SHELL JS
   Masthead behavior: live clock, ticker tape, notifications, toast
   ===================================================================== */
(function () {
  'use strict';

  // ============================================================
  // FORMATTING HELPERS — exposed on window for page scripts
  // ============================================================
  window.fmtRON = function (n, dec) {
    if (typeof dec !== 'number') dec = 2;
    return n.toLocaleString('ro-RO', { minimumFractionDigits: dec, maximumFractionDigits: dec });
  };

  // ============================================================
  // TICKER TAPE
  // ============================================================
  const tapeData = [
    { t: 'BET',  p: 17842.30, c: 0.82,  gain: true },
    { t: 'TLV',  p: 28.40,    c: 1.21,  gain: true },
    { t: 'EL',   p: 11.30,    c: 0.71,  gain: true },
    { t: 'H2O',  p: 12.15,    c: 0.49,  gain: true },
    { t: 'SNP',  p: 0.612,    c: -0.33, gain: false },
    { t: 'FP',   p: 2.084,    c: -0.12, gain: false },
    { t: 'DIGI', p: 64.80,    c: 0.94,  gain: true },
    { t: 'M',    p: 18.90,    c: -0.21, gain: false },
    { t: 'BRD',  p: 21.05,    c: 0.34,  gain: true },
    { t: 'TGN',  p: 380.00,   c: 0.00,  gain: true },
  ];

  const tape = document.getElementById('tapeTrack');
  if (tape) {
    const render = (arr) => arr.map(x => {
      const cls = x.gain ? 'gain' : 'loss';
      const sign = x.c > 0 ? '+' : '';
      const dec = x.p < 5 ? 3 : 2;
      return '<span>' + x.t + ' <strong>' + window.fmtRON(x.p, dec) + '</strong> <span class="' + cls + '">' + sign + x.c.toFixed(2) + '%</span></span>';
    }).join('');
    tape.innerHTML = render(tapeData) + render(tapeData);
  }

  // ============================================================
  // LIVE CLOCK
  // ============================================================
  const clock = document.getElementById('liveClock');
  if (clock) {
    const tick = () => {
      const now = new Date();
      clock.textContent = now.toLocaleTimeString('ro-RO', {
        hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false
      });
    };
    tick();
    setInterval(tick, 1000);
  }

  // ============================================================
  // NOTIFICATIONS DROPDOWN
  // ============================================================
  const notifBtn = document.getElementById('notifBtn');
  const notifDropdown = document.getElementById('notifDropdown');
  const notifBadge = document.getElementById('notifBadge');
  const markAllRead = document.getElementById('markAllRead');

  if (notifBtn && notifDropdown) {
    notifBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      notifDropdown.classList.toggle('open');
    });
    document.addEventListener('click', (e) => {
      if (!notifDropdown.contains(e.target) && !notifBtn.contains(e.target)) {
        notifDropdown.classList.remove('open');
      }
    });
  }
  if (markAllRead) {
    markAllRead.addEventListener('click', (e) => {
      e.preventDefault();
      document.querySelectorAll('.notif-item').forEach(n => n.classList.add('read'));
      if (notifBadge) notifBadge.style.display = 'none';
    });
  }

  // ============================================================
  // TOAST — exposed on window for any page to call
  // ============================================================
  let toastTimer;
  window.showToast = function (msg, title, error) {
    let t = document.getElementById('toast');
    if (!t) {
      t = document.createElement('div');
      t.id = 'toast';
      t.className = 'toast';
      t.setAttribute('role', 'status');
      t.setAttribute('aria-live', 'polite');
      document.body.appendChild(t);
    }
    t.classList.toggle('error', !!error);
    t.innerHTML = '<strong>' + (title || 'Notificare') + '</strong>' + msg +
      '<small>' + new Date().toLocaleTimeString('ro-RO', { hour: '2-digit', minute: '2-digit' }) +
      ' · DIPN Invest</small>';
    t.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('show'), 3400);
  };
})();
