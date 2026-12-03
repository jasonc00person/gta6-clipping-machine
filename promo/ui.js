// The flat layer on top of the 3D: title, captions, cards, stamps, the phone, the end card.
// Every item has t0 and t1 (seconds) and draws itself for a time t, so a frame never depends
// on the frame before it.
const clamp01 = (x) => Math.max(0, Math.min(1, x));
const ease = (k) => 1 - Math.pow(1 - clamp01(k), 3);
const pop = (k) => { k = clamp01(k); return 1 + 2.2 * Math.pow(k - 1, 3) + 1.2 * Math.pow(k - 1, 2); };
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
// *word* marks the accent word
const mark = (s) => esc(s).replace(/\*([^*]+)\*/g, '<b>$1</b>');

function el(parent, cls, html = '') {
  const e = document.createElement('div');
  e.className = cls;
  e.innerHTML = html;
  parent.appendChild(e);
  return e;
}
const place = (e, it) => {
  if (it.x != null) e.style.left = it.x + 'px';
  if (it.y != null) e.style.top = it.y + 'px';
  if (it.w != null) e.style.width = it.w + 'px';
};

const KINDS = {
  title(root, it) {
    const e = el(root, 'title');
    // "*two words*" becomes "*two* *words*", so each word can light up on its own
    const text = it.text.replace(/\*([^*]+)\*/g, (_, m) => m.split(/\s+/).map((w) => `*${w}*`).join(' '));
    const words = text.split(/\s+/).map((w) => {
      const s = document.createElement('span');
      s.innerHTML = mark(w) + ' ';
      e.appendChild(s);
      return s;
    });
    return (lt) => {
      const step = (it.read || 2) / words.length;
      words.forEach((s, i) => s.style.opacity = 0.7 + 0.3 * clamp01((lt - i * step) / 0.12));
    };
  },
  cap(root, it) {
    const e = el(root, 'cap', mark(it.text));
    place(e, it);
    return (lt) => {
      const k = ease(lt / 0.14);
      e.style.opacity = k;
      e.style.transform = `translateY(${(1 - k) * 10}px)`;
    };
  },
  note(root, it) {
    const e = el(root, 'note', `<span>${esc(it.text)}</span>`);
    place(e, it);
    return () => {};
  },
  hud(root, it) {
    const e = el(root, 'hud', `<div class="l">${esc(it.label || '')}</div><div class="v"></div><div class="s">${esc(it.sub || '')}</div>`);
    place(e, it);
    const v = e.querySelector('.v');
    return (lt) => {
      const k = ease(lt / 0.22);
      e.style.opacity = k;
      e.style.transform = `translateX(${(k - 1) * 40}px)`;
      let val = it.value;
      if (Array.isArray(it.steps)) for (const [at, s] of it.steps) if (lt >= at) val = s;
      v.textContent = val;
    };
  },
  notif(root, it) {
    const e = el(root, 'notif', `<div class="ic" style="background:${it.color || '#2f7f6f'}">${esc(it.icon || '')}</div>
      <div class="tx"><div class="h"><span>${esc(it.app || '')}</span><i>${esc(it.when || 'now')}</i></div>
      <div class="t">${esc(it.title || '')}</div><div class="b">${esc(it.body || '')}</div></div>`);
    place(e, it);
    return (lt) => {
      const k = pop(lt / 0.34);
      e.style.opacity = clamp01(lt / 0.1);
      e.style.transform = `translateY(${(k - 1) * 220}px)`;
    };
  },
  stamp(root, it) {
    const e = el(root, 'stamp', esc(it.text));
    place(e, it);
    if (it.color) { e.style.color = it.color; e.style.borderColor = it.color; }
    return (lt) => {
      const k = clamp01(lt / 0.16), s = 2.6 - 1.6 * ease(k), j = lt < 0.34 ? Math.sin(lt * 90) * (0.34 - lt) * 10 : 0;
      e.style.opacity = k;
      e.style.transform = `translate(${j}px,0) rotate(${it.tilt ?? -8}deg) scale(${s})`;
    };
  },
  inbox(root, it) {
    const rows = it.rows.map((r, i) => `<div class="row${i === it.hot ? ' hot' : ''}"><div class="av" style="background:${r[2] || '#9aa3b2'}">${esc(r[0][0])}</div>
      <div><div class="f">${esc(r[0])}</div><div class="sb">${esc(r[1])}</div></div></div>`).join('');
    const e = el(root, 'inbox', `<div class="bar"><span>Inbox</span><em></em></div><div class="win"><div class="list">${rows}</div></div>`);
    place(e, it);
    const list = e.querySelector('.list'), em = e.querySelector('em'), n = it.hot, H = 118;   // the rows above the hot one arrive and push it down
    return (lt) => {
      const k = ease(lt / 0.25);
      e.style.opacity = k;
      e.style.transform = `translateY(${(1 - k) * 60}px)`;
      const shown = Math.min(n, Math.max(0, (lt - (it.wait || 0.3)) / (it.every || 0.16)));
      const f = Math.floor(shown), sm = f + ease((shown - f) / 0.6);
      list.style.transform = `translateY(${-(n - sm) * H}px)`;
      em.textContent = `${(it.count0 || 1) + Math.round(shown / Math.max(1, n) * ((it.count1 || 41) - (it.count0 || 1)))} unread`;
    };
  },
  phone(root, it) {
    const e = el(root, 'phone', `<div class="scr"><img><u></u></div>`);
    place(e, it);
    const img = e.querySelector('img'), tap = e.querySelector('u'), scr = e.querySelector('.scr');
    scr.style.height = (it.h || 700) + 'px';
    img.style.top = -(it.crop || 0) + 'px';
    let last = -1;
    return (lt) => {
      const k = ease(lt / 0.3);
      e.style.opacity = clamp01(lt / 0.15);
      e.style.transform = `translateY(${(1 - k) * 90}px)`;
      if (it.tap) {   // [x, y, seconds]: a finger press on the screen
        const p = (lt - it.tap[2]) / 0.4;
        Object.assign(tap.style, { left: it.tap[0] + 'px', top: it.tap[1] + 'px', opacity: p > 0 && p < 1 ? 1 - p * p : 0, transform: `scale(${0.5 + clamp01(p)})` });
      }
      const i = Math.max(0, Math.min(it.frames - 1, Math.floor(lt * 30)));
      if (i === last) return null;
      last = i;
      img.src = `${it.dir}/${String(i + 1).padStart(4, '0')}.jpg`;
      return img.decode().catch(() => {});
    };
  },
  end(root, it) {
    const e = el(root, 'end', `<div class="brand">${esc(it.brand)}</div><div class="l1">${esc(it.line1 || '')}</div><div class="l2">${esc(it.line2 || '')}</div>
      <div class="btn">${esc(it.button || 'See how it works')} <span>→</span></div><div class="sub">${esc(it.sub || '')}</div>`);
    if (it.bg) e.style.background = it.bg;
    const p = ['brand', 'l1', 'l2', 'btn', 'sub'].map((c) => e.querySelector('.' + c));
    if (it.ink) { p[0].style.color = it.accent; p[1].style.color = it.ink; p[4].style.color = it.ink; }
    const at = it.beats || [0, 0.2, 0.55, 1.1, 1.3];
    return (lt) => {
      e.style.opacity = clamp01(lt / 0.25);
      p.forEach((x, i) => {
        const k = ease((lt - at[i]) / 0.3);
        x.style.opacity = k;
        x.style.transform = `translateY(${(1 - k) * 26}px)`;
      });
    };
  },
};

export function buildUI(root, plan) {
  root.style.setProperty('--accent', plan.accent || '#ff5a3c');
  el(root, 'vignette');
  const items = plan.ui.map((it) => {
    const before = root.children.length;
    const upd = KINDS[it.type](root, it);
    return { it, upd, node: root.children[before] };
  });
  return {
    async draw(t) {
      const waits = [];
      for (const { it, upd, node } of items) {
        const on = t >= it.t0 && t < it.t1;
        node.style.display = on ? '' : 'none';
        if (on) waits.push(upd(t - it.t0));
      }
      await Promise.all(waits);
    },
  };
}
