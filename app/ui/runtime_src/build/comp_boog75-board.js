function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
/* The one big keyboard of the window: case, keys, choice by click, by frame and by double click. No bridge calls. */
(() => {
  const {
    useState,
    useRef,
    useEffect,
    useLayoutEffect
  } = React;
  const W = 628,
    H = 267;
  const arrows = {
    '` (Ё)': '`',
    Up: '↑',
    Dn: '↓',
    Lt: '←',
    Rt: '→'
  };
  // Names of assignments that are longer than a keycap.
  const short = {
    'Page Up': 'PgUp',
    'Page Down': 'PgDn',
    'AdvanceKey': 'Adv',
    'Right Alt': 'R Alt',
    'Right Ctrl': 'R Ctrl',
    'Right Shift': 'R Shift',
    'Left Ctrl': 'L Ctrl',
    'Left Shift': 'L Shift',
    'Print Screen': 'PrtSc',
    'Scroll Lock': 'ScrLk',
    'Backspace': 'Back',
    'Num Lock': 'NumLk'
  };
  const cap = name => short[name] || name;
  const keyName = k => arrows[k.name] || k.name;
  const keyPos = k => ({
    position: 'absolute',
    left: `${Number(k.x) / W * 100}%`,
    top: `${Number(k.y) / H * 100}%`,
    width: `${Number(k.width) / W * 100}%`,
    height: `${Number(k.height) / H * 100}%`
  });
  // The name of an assignment is as long as it is; on a narrow key its letters are smaller.
  const long = name => [...name].reduce((sum, c) => sum + (/[ШЩЖМЮФЫWM]/i.test(c) ? 1.05 : .64), 0);
  const fit = (k, name) => name && long(name) > 2.6 ? {
    fontSize: `clamp(6px,${Math.min(1.75, Number(k.width) / W * 100 * .9 / long(name)).toFixed(2)}cqw,17px)`
  } : undefined;
  // Keys touched by the frame, as indices.
  const inside = (layout, [ax, ay], [bx, by]) => {
    const x0 = Math.min(ax, bx),
      x1 = Math.max(ax, bx),
      y0 = Math.min(ay, by),
      y1 = Math.max(ay, by);
    return layout.filter(k => {
      const x = Number(k.x),
        y = Number(k.y);
      return x < x1 && x + Number(k.width) > x0 && y < y1 && y + Number(k.height) > y0;
    }).map(k => Number(k.index));
  };

  // A double click, as in Wootility: WASD and the arrows are groups of their own, any other key chooses all the rest.
  // The space bar and Escape stay out of it (the owner's wish): a double click on one of them chooses only itself.
  const GROUPS = [['KeyW', 'KeyA', 'KeyS', 'KeyD'], ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'], ['Space'], ['Escape']];
  const groupOf = (layout, i) => {
    const code = layout.find(k => Number(k.index) === i)?.code,
      own = GROUPS.find(g => g.includes(code));
    return layout.filter(k => own ? own.includes(k.code) : !GROUPS.flat().includes(k.code)).map(k => Number(k.index));
  };

  // A frame may begin on any empty place of the window beside or above the keyboard, so there is no need to hit the case.
  // It stops at the lines right below the keyboard (data-board-note): under them are the settings, not keys (the owner's wish).
  const TAKEN = '.a2-card,[role=dialog],dialog,.a2-apply,.a2-menu,.a2-help-text,button,input,select,textarea,a,label,summary,[role=slider],[contenteditable]';
  const Case = React.forwardRef(({
    children,
    className = '',
    ...rest
  }, ref) => /*#__PURE__*/React.createElement("div", {
    className: "a2-case"
  }, /*#__PURE__*/React.createElement("div", _extends({
    ref: ref,
    className: 'a2-keys ' + className
  }, rest), children)));

  /* view(i,k) gives {top,low (corners),main,foot,tone 0..1,colour,ink,title,label,disabled,dim}, badge and side are the corners at the top, faint: as Press.
     onArea(indices,add) turns the frame on, onClear is Escape. */
  function Board({
    layout,
    label,
    view,
    selected,
    onKey,
    onArea,
    onDouble,
    onClear,
    busy
  }) {
    const box = useRef(null),
      skip = useRef(false),
      stop = useRef(null),
      [area, setArea] = useState(null);
    useEffect(() => () => stop.current?.(), []);
    // Before other listeners: an open menu or explanation is still on the screen then, and Escape belongs to it.
    useEffect(() => {
      if (!onClear) return;
      const esc = e => {
        if (e.key !== 'Escape' || e.defaultPrevented) return;
        if (stop.current) {
          stop.current();
          e.preventDefault();
          return;
        }
        if (!busy && selected?.size && !document.querySelector('.a2-menu,.a2-help-text')) onClear();
      };
      window.addEventListener('keydown', esc, true);
      return () => window.removeEventListener('keydown', esc, true);
    });
    const floor = () => Math.max(...[box.current.closest('.a2-case'), ...(box.current.closest('.a2-page')?.querySelectorAll('[data-board-note]') || [])].map(e => e.getBoundingClientRect().bottom));
    // In units of the keyboard. The frame ends at the edge of the page: drawn further it would make the page longer.
    const at = e => {
      const r = box.current.getBoundingClientRect(),
        p = box.current.closest('.a2-page')?.getBoundingClientRect(),
        keep = (v, a, b) => p ? Math.min(Math.max(v, a + 2), b - 2) : v;
      return [(keep(e.clientX, p?.left, p?.right) - r.left) / r.width * W, (keep(e.clientY, p?.top, Math.min(p?.bottom, floor() + 2)) - r.top) / r.height * H];
    };
    const down = e => {
      if (!onArea || busy || e.button !== 0 || !box.current?.offsetWidth || e.clientY > floor()) return;
      if (!box.current.contains(e.target)) {
        if (e.target !== e.currentTarget && !e.target.closest?.('.a2-main,.a2-side,.a2-rail') || e.target.closest(TAKEN)) return; // the theme window lies outside of these
        if (e.target.matches?.('.a2-page,.a2-side') && e.clientX >= e.target.getBoundingClientRect().left + e.target.clientWidth) return; // the scroll bar
      }
      const from = at(e),
        add = e.ctrlKey || e.shiftKey;
      let moved = false,
        to = from;
      const move = m => {
        to = at(m);
        if (!moved && Math.hypot(to[0] - from[0], to[1] - from[1]) < 8) return;
        moved = true;
        setArea([from, to]);
      };
      const still = s => s.preventDefault(); // no text is marked on the way
      const end = () => {
        window.removeEventListener('selectstart', still);
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerup', up);
        window.removeEventListener('pointercancel', end);
        stop.current = null;
        setArea(null);
      };
      const up = () => {
        end();
        if (!moved) return;
        skip.current = true;
        setTimeout(() => {
          skip.current = false;
        }, 0);
        onArea(inside(layout, from, to), add);
      };
      stop.current?.();
      stop.current = end;
      window.addEventListener('selectstart', still);
      window.addEventListener('pointermove', move);
      window.addEventListener('pointerup', up);
      window.addEventListener('pointercancel', end);
    };
    useEffect(() => {
      if (!onArea) return;
      const p = box.current?.closest('.a2') || box.current;
      p.addEventListener('pointerdown', down);
      return () => p.removeEventListener('pointerdown', down);
    });
    const frame = area && {
      left: `${Math.min(area[0][0], area[1][0]) / W * 100}%`,
      top: `${Math.min(area[0][1], area[1][1]) / H * 100}%`,
      width: `${Math.abs(area[0][0] - area[1][0]) / W * 100}%`,
      height: `${Math.abs(area[0][1] - area[1][1]) / H * 100}%`
    };
    return /*#__PURE__*/React.createElement(Case, {
      ref: box,
      role: "group",
      "aria-label": label,
      onClickCapture: e => {
        if (skip.current) {
          e.stopPropagation();
          e.preventDefault();
        }
      }
    }, layout.map(k => {
      const i = Number(k.index),
        v = view(i, k) || {},
        on = !!selected?.has(i);
      return /*#__PURE__*/React.createElement("button", {
        key: i,
        type: "button",
        className: 'a2-key' + (on ? ' on' : '') + (v.dim ? ' dim' : '') + (v.corners ? ' corners' : ''),
        disabled: busy || !!v.disabled,
        "aria-pressed": on,
        "aria-label": v.label,
        title: v.title || keyName(k),
        onClick: () => onKey?.(i),
        onDoubleClick: e => onDouble?.(i, e.shiftKey),
        style: {
          ...keyPos(k),
          ...(v.colour ? {
            background: v.colour,
            color: v.ink || '#fff'
          } : v.tone != null ? {
            background: `color-mix(in srgb,var(--accent) ${Math.round(6 + v.tone * 44)}%,var(--a2-key))`
          } : {})
        }
      }, /*#__PURE__*/React.createElement("span", {
        className: "a2-key-name",
        style: fit(k, v.name)
      }, v.name || keyName(k)), v.top != null && /*#__PURE__*/React.createElement("span", {
        className: "a2-key-top"
      }, v.top), !!v.badge && /*#__PURE__*/React.createElement("span", {
        className: 'a2-key-badge' + (v.off ? ' off' : '')
      }, v.badge), !!v.side && /*#__PURE__*/React.createElement("span", {
        className: 'a2-key-side' + (v.faint ? ' faint' : '')
      }, v.side), !!v.low && /*#__PURE__*/React.createElement("span", {
        className: "a2-key-low"
      }, v.low), v.main != null && /*#__PURE__*/React.createElement("span", {
        className: "a2-key-main"
      }, v.main), v.foot && /*#__PURE__*/React.createElement("span", {
        className: "a2-key-foot"
      }, v.foot));
    }), frame && /*#__PURE__*/React.createElement("div", {
      className: "a2-frame",
      style: frame
    }));
  }

  // Long explanations live behind a question mark: the mouse over it is enough, a click keeps it open. In reach of the keyboard as well.
  function Help({
    text,
    label
  }) {
    const [open, setOpen] = useState(''),
      [spot, setSpot] = useState({}),
      box = useRef(null),
      note = useRef(null),
      wait = useRef(0);
    const hover = on => {
      clearTimeout(wait.current);
      wait.current = setTimeout(() => setOpen(o => o === 'kept' ? o : on ? 'seen' : ''), on ? 120 : 180);
    };
    useEffect(() => () => clearTimeout(wait.current), []);
    // The text never leaves the page: it moves to the left or above the question mark.
    useLayoutEffect(() => {
      if (!open) {
        setSpot({});
        return;
      }
      const t = note.current.getBoundingClientRect(),
        p = (box.current.closest('.a2-page') || document.documentElement).getBoundingClientRect(),
        b = box.current.getBoundingClientRect();
      const left = Math.max(p.left + 4 - b.left, Math.min(0, p.right - 16 - b.left - t.width)),
        up = b.bottom + 8 + t.height > p.bottom - 6 && b.top - 8 - t.height > p.top;
      setSpot({
        left,
        ...(up ? {
          top: 'auto',
          bottom: 'calc(100% + 8px)'
        } : {})
      });
    }, [!!open]);
    useEffect(() => {
      if (!open) return;
      const away = e => {
          if (!box.current?.contains(e.target)) setOpen('');
        },
        esc = e => {
          if (e.key === 'Escape') setOpen('');
        };
      document.addEventListener('pointerdown', away);
      document.addEventListener('keydown', esc);
      return () => {
        document.removeEventListener('pointerdown', away);
        document.removeEventListener('keydown', esc);
      };
    }, [!!open]);
    return /*#__PURE__*/React.createElement("span", {
      ref: box,
      className: "a2-help",
      onMouseEnter: () => hover(true),
      onMouseLeave: () => hover(false)
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      "aria-label": label,
      "aria-expanded": !!open,
      onClick: () => {
        clearTimeout(wait.current);
        setOpen(o => o === 'kept' ? '' : 'kept');
      }
    }, "?"), open && /*#__PURE__*/React.createElement("span", {
      ref: note,
      role: "note",
      className: "a2-help-text",
      style: spot
    }, text));
  }
  function Tabs({
    items,
    value,
    onChange,
    label,
    disabled
  }) {
    return /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": label,
      className: "a2-tabs"
    }, items.map(([id, title]) => /*#__PURE__*/React.createElement("button", {
      key: id,
      type: "button",
      "data-tab": id,
      "aria-pressed": value === id,
      disabled: disabled,
      className: value === id ? 'on' : '',
      onClick: () => value !== id && onChange(id)
    }, title)));
  }
  function Switch({
    checked,
    onChange,
    disabled,
    label
  }) {
    return /*#__PURE__*/React.createElement("button", {
      type: "button",
      role: "switch",
      "aria-checked": checked,
      "aria-label": label,
      disabled: disabled,
      className: 'a2-switch' + (checked ? ' on' : ''),
      onClick: () => onChange(!checked)
    }, /*#__PURE__*/React.createElement("span", null));
  }
  Object.assign(window, {
    AetherBoog75Case: Case,
    AetherBoog75Board: Board,
    AetherBoog75Group: groupOf,
    AetherBoog75Help: Help,
    AetherBoog75Tabs: Tabs,
    AetherBoog75Switch: Switch,
    AetherBoog75Key: {
      name: keyName,
      pos: keyPos,
      cap
    }
  });
})();