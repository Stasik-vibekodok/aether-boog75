function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
/* Remap: the keyboard, and beside it everything a key can be, in groups. Drag onto a key, or choose keys and click.
   Nothing goes to the keyboard before the bar at the bottom is confirmed; then all changed keys go in one checked write.
   The tabs above the keyboard are the layers of Fn. The keyboard cannot tell what is in them, see boog75_layers.py. */
(() => {
  const {
    useState,
    useEffect,
    useRef,
    useMemo
  } = React;
  const GROUPS = [['basic', 'Letters and digits', 'Буквы и цифры'], ['extended', 'Special keys', 'Служебные'], ['function', 'F1–F24', 'F1–F24'], ['numpad', 'Number pad', 'Цифровой блок'], ['media', 'Sound and media', 'Звук и музыка'], ['apps', 'Programs and browser', 'Программы и браузер'], ['mouse', 'Mouse', 'Мышь'], ['keyboard', 'Light and Win lock', 'Подсветка и блокировка Win'], ['macros', 'Macros', 'Макросы'], ['off', 'Off', 'Отключить']];
  // Without one of these a person may be stuck, so it is said before writing.
  const NEEDED = [13, 8, 27, 32, 160, 162, 164, 91, 9, 37, 38, 39, 40];

  // The list of macros for screens that only read it.
  function useMacros(every, stamp) {
    const [state, setState] = useState(null),
      able = typeof window.pywebview?.api?.macros_status === 'function';
    const ask = async (name, ...args) => {
      try {
        const r = await window.pywebview.api[name](...args);
        if (r?.ok) setState(old => JSON.stringify(old) === JSON.stringify(r.macros) ? old : r.macros);
        return r;
      } catch {
        return {
          ok: false,
          error: 'Aether did not answer'
        };
      }
    };
    useEffect(() => {
      if (!able) return;
      ask('macros_status');
      if (!every) return;
      const id = setInterval(() => {
        if (!document.hidden) ask('macros_status');
      }, every);
      return () => clearInterval(id);
    }, [able, stamp]);
    return [state, ask, able];
  }

  // The same assignments for DKS and Mod Tap: the name of a code, and what a list to choose from holds, in the groups of the Remap screen.
  // `stamp`: when it changes, the macros are asked for again. Saving a sound or program key can make one.
  function useOutputs(lang, options, stamp) {
    const [macros] = useMacros(0, stamp),
      mine = macros?.macros || [],
      signs = Object.fromEntries(mine.map(m => [m.sign, m])),
      named = o => lang === 'ru' && o.ru || o.label;
    const name = c => {
      const o = options.find(x => x.code === c);
      return signs[c] ? '▶ ' + signs[c].name : o ? named(o) : '0x' + Number(c).toString(16).toUpperCase();
    };
    const one = o => /*#__PURE__*/React.createElement("option", {
        key: o.code,
        value: o.code
      }, named(o)),
      left = options.filter(o => !signs[o.code]);
    const list = /*#__PURE__*/React.createElement(React.Fragment, null, left.filter(o => !o.group).map(one), GROUPS.map(([id, en, ru]) => {
      const inside = id === 'macros' ? mine.map(m => /*#__PURE__*/React.createElement("option", {
        key: m.sign,
        value: m.sign
      }, '▶ ' + m.name)) : left.filter(o => o.group === id).map(one);
      return inside.length ? /*#__PURE__*/React.createElement("optgroup", {
        key: id,
        label: lang === 'ru' ? ru : en
      }, inside) : null;
    }));
    const lost = codes => options.filter(o => codes.includes(o.code) && ['media', 'apps'].includes(o.group)).map(named);
    return {
      name,
      list,
      lost,
      off: macros?.on === false
    };
  }
  // The firmware sends these keys wrongly from DKS and Mod Tap (LOST in boog75_codes.py), so saving puts a macro there.
  function ThroughMacro({
    lang,
    outputs,
    codes
  }) {
    const tx = (en, ru) => lang === 'ru' ? ru : en,
      names = outputs.lost(codes);
    if (!names.length) return null;
    return /*#__PURE__*/React.createElement("p", {
      role: "note",
      "data-testid": "through-macro",
      className: "text-sm mt-3 a2-fx-note"
    }, names.join(', '), ": ", tx('Aether makes a macro for it when you save, and the macro presses it. It works while Aether is running.', 'при сохранении Aether сам сделает макрос, и нажимать будет он. Работает, пока Aether запущен.'), outputs.off && /*#__PURE__*/React.createElement("b", {
      className: "block text-amber-400"
    }, tx('Macros are off now: turn on “Macros work” on the Macros screen first.', 'Макросы сейчас выключены: сначала включите «Макросы работают» на экране «Макросы».')));
  }
  const EMPTY = 0xE6; // nothing, as the maker writes it in the layers of Fn + Shift and Fn + Shift + Alt
  const TABS = [[0, 'Without Fn', 'Без Fn'], [1, 'Fn', 'Fn'], [2, 'Fn + Shift', 'Fn + Shift'], [3, 'Fn + Shift + Alt', 'Fn + Shift + Alt']];

  // The chosen layer. What is not written yet stays while another one is looked at.
  function Remap({
    layers,
    onLayers,
    ...rest
  }) {
    const {
        lang,
        busy,
        call,
        writeLock,
        connected,
        buttonClass,
        cardClass
      } = rest,
      tx = (en, ru) => lang === 'ru' ? ru : en;
    const [layer, setLayer] = useState(0),
      [drafts, setDrafts] = useState({}),
      at = layers ? layer : 0;
    useEffect(() => {
      let gone = false;
      if (typeof window.pywebview?.api?.layers_read === 'function') window.pywebview.api.layers_read().then(r => {
        if (!gone && r?.ok) onLayers(r.layers);
      }).catch(() => {});
      return () => {
        gone = true;
      };
    }, [connected]);
    const setDraft = change => setDrafts(old => {
      const was = old[at] || {},
        next = typeof change === 'function' ? change(was) : change;
      return next === was ? old : {
        ...old,
        [at]: next
      };
    });
    const own = useMemo(() => {
      if (!at) return null;
      const held = new Set(layers.held[at]),
        keymap = layers.maps[at].map(k => ({
          ...k,
          parameter: 0,
          label: ''
        }));
      const known = Object.entries(layers.names).map(([c, n]) => ({
        code: Number(c),
        label: n[0],
        ru: n[1],
        cap: n[2]
      }));
      return {
        keymap,
        known,
        options: layers.options,
        indices: keymap.map(k => k.index).filter(i => !held.has(i)),
        taken: {},
        undo: layers.undo
      };
    }, [layers, at]);
    const tabs = !!layers && /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2"
    }, /*#__PURE__*/React.createElement(window.AetherBoog75Tabs, {
      label: tx('Layer', 'Слой'),
      value: 'layer' + at,
      disabled: busy,
      onChange: id => setLayer(Number(id.slice(5))),
      items: TABS.map(([id, en, ru]) => ['layer' + id, tx(en, ru) + (Object.keys(drafts[id] || {}).length ? ' ●' : '')])
    }), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('What are the layers?', 'Что такое слои?'),
      text: tx('A layer is what the keys do while you hold Fn, Fn + Shift or Fn + Shift + Alt. Press them in this order: Fn, then Shift, then Alt. The keyboard keeps the layers itself, so they work without Aether too.\n\nKeys that are dim cannot be changed: they hold the layer or belong to the keyboard, as in the program of the maker.\n\nThe keyboard cannot tell what is in its layers. This picture is what the maker has set and what Aether has written. If you changed a layer in another program, choose those keys and press “Write again”.\n\nA firmware update and holding Fn + Esc for five seconds put the layers of the maker back.', 'Слой это то, что делают клавиши, пока вы держите Fn, Fn + Shift или Fn + Shift + Alt. Нажимайте в таком порядке: Fn, потом Shift, потом Alt. Слои хранит сама клавиатура, поэтому они работают и без Aether.\n\nБледные клавиши изменить нельзя: они включают слой или заняты самой клавиатурой, как и в программе производителя.\n\nКлавиатура не умеет сообщать, что записано в слоях. Здесь показано то, что задал производитель, и то, что записал Aether. Если вы меняли слой в другой программе, выберите эти клавиши и нажмите «Записать снова».\n\nОбновление прошивки и удержание Fn + Esc пять секунд возвращают слои производителя.')
    }));
    const lost = !!layers?.lost && /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      role: "alert",
      "data-testid": "layers-lost"
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('The keyboard was reset, and its Fn layers are those of the maker again. Your keys there: ', 'Клавиатура была сброшена, и в слоях Fn снова назначения производителя. Ваших клавиш там было: '), /*#__PURE__*/React.createElement("b", null, layers.lost), "."), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: busy || !connected || !!writeLock,
      onClick: () => call('layers_back', true)
    }, tx('Put mine back', 'Вернуть мои')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => call('layers_back', false)
    }, tx('Leave as it is', 'Оставить как есть'))));
    return /*#__PURE__*/React.createElement(Keys, _extends({
      key: at
    }, rest, own || {}, {
      layer: at,
      draft: drafts[at] || {},
      setDraft,
      tabs,
      lost
    }));
  }
  function Keys({
    lang,
    layout,
    keymap,
    options,
    indices,
    taken,
    undo,
    busy,
    connected,
    writeLock,
    call,
    buttonClass,
    cardClass,
    keyText,
    onMacros,
    start,
    layer,
    known,
    draft,
    setDraft,
    tabs,
    lost
  }) {
    const tx = (en, ru) => lang === 'ru' ? ru : en;
    const [chosen, setChosen] = useState(() => new Set()),
      [shut, setShut] = useState(() => new Set()),
      [search, setSearch] = useState(''),
      [armed, setArmed] = useState(start?.code ?? null),
      [drag, setDrag] = useState(null);
    const [macros] = useMacros(),
      box = useRef(null),
      skip = useRef(false),
      stop = useRef(null);
    useEffect(() => () => stop.current?.(), []);
    // From the macros screen: its macro is chosen already, show where it stands.
    useEffect(() => {
      const list = document.querySelector('.a2-remap-scroll'),
        part = start && list?.querySelector('[data-group=' + start.group + ']');
      if (part) list.scrollTop += part.getBoundingClientRect().top - list.getBoundingClientRect().top;
    }, [start, macros]);
    const now = Object.fromEntries(keymap.map(k => [k.index, k])),
      free = new Set(indices);
    // What was written, or has changed elsewhere, is no draft any more.
    useEffect(() => {
      if (keymap.length) setDraft(old => {
        const next = Object.fromEntries(Object.entries(old).filter(([i, c]) => free.has(Number(i)) && now[i]?.code !== c));
        return Object.keys(next).length === Object.keys(old).length ? old : next;
      });
    }, [keymap]);
    const signs = Object.fromEntries((macros?.macros || []).map(m => [m.sign, m])),
      byCode = Object.fromEntries([...(known || []), ...options].map(o => [o.code, o]));
    const full = c => signs[c] ? tx('Macro', 'Макрос') + ' «' + signs[c].name + '»' : byCode[c] ? lang === 'ru' ? byCode[c].ru : byCode[c].label : '0x' + c.toString(16).toUpperCase();
    const cap = c => signs[c] ? '▶ ' + signs[c].name : byCode[c]?.cap ?? full(c);
    const codeOf = i => draft[i] ?? now[i]?.code;
    const put = (list, code) => {
      const ok = list.filter(i => free.has(i));
      if (!ok.length) return;
      setDraft(old => {
        const next = {
          ...old
        };
        for (const i of ok) {
          const c = code === 0 && now[i].plain === EMPTY ? EMPTY : code;
          if (now[i].code === c) delete next[i];else next[i] = c;
        }
        return next;
      });
    };
    const pickTile = code => {
      if (skip.current) return;
      if (chosen.size) {
        put([...chosen], code);
        setChosen(new Set());
        setArmed(null);
      } else setArmed(armed === code ? null : code);
    };
    const pickKey = i => {
      if (armed != null) {
        put([i], armed);
        setArmed(null);
        return;
      }
      setChosen(old => {
        const next = new Set(old);
        next.has(i) ? next.delete(i) : next.add(i);
        return next;
      });
    };
    // Own dragging: the one of the browser shows a wrong pointer in WebView2 and cannot be stopped with Escape in time.
    const keyAt = e => {
      const el = document.elementFromPoint(e.clientX, e.clientY)?.closest?.('.a2-key');
      if (!el || !box.current?.contains(el)) return null;
      const n = [...box.current.querySelectorAll('.a2-key')].indexOf(el);
      return n < 0 ? null : Number(layout[n].index);
    };
    const grab = (e, code) => {
      if (busy || e.button !== 0) return;
      const from = [e.clientX, e.clientY];
      let moved = false;
      const move = m => {
        if (!moved && Math.hypot(m.clientX - from[0], m.clientY - from[1]) < 6) return;
        moved = true;
        m.preventDefault();
        setDrag({
          code,
          x: m.clientX,
          y: m.clientY,
          over: keyAt(m)
        });
      };
      const end = () => {
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerup', up);
        window.removeEventListener('pointercancel', end);
        window.removeEventListener('keydown', esc, true);
        stop.current = null;
        setDrag(null);
      };
      const esc = k => {
        if (k.key === 'Escape') {
          k.preventDefault();
          end();
        }
      };
      const up = u => {
        const i = moved ? keyAt(u) : null;
        end();
        if (!moved) return;
        skip.current = true;
        setTimeout(() => {
          skip.current = false;
        }, 0);
        if (i != null) put(chosen.has(i) ? [...chosen] : [i], code);
      };
      stop.current?.();
      stop.current = end;
      window.addEventListener('pointermove', move);
      window.addEventListener('pointerup', up);
      window.addEventListener('pointercancel', end);
      window.addEventListener('keydown', esc, true);
    };
    const changes = Object.entries(draft).map(([i, c]) => [Number(i), now[i]?.code, c]).filter(c => c[1] != null).sort((a, b) => a[0] - b[0]);
    const after = new Set(keymap.map(k => codeOf(k.index))),
      gone = layer ? [] : NEEDED.filter(c => keymap.some(k => k.code === c) && !after.has(c));
    const plain = list => {
      setDraft(old => {
        const next = {
          ...old
        };
        for (const i of list) if (free.has(i)) {
          if (now[i].code === now[i].plain) delete next[i];else next[i] = now[i].plain;
        }
        return next;
      });
      setChosen(new Set());
    };
    const moved = keymap.filter(k => free.has(k.index) && codeOf(k.index) !== k.plain).map(k => k.index);
    // The search sees every name that the list shows, in both languages, and the words in any order.
    const NOTHING = ['Key does nothing', 'Клавиша ничего не делает'],
      words = search.trim().toLowerCase(),
      each = words.split(/\s+/);
    const found = words ? options.filter(o => {
      const names = [o.label, o.ru, o.cap, ...(o.code === 0 ? NOTHING : [])].join('\n').toLowerCase();
      return each.every(w => names.includes(w));
    }) : options;
    const mine = (layer ? [] : macros?.macros || []).filter(m => !words || each.every(w => m.name.toLowerCase().includes(w)));
    const why = {
      dks: 'DKS',
      mt: 'Mod Tap',
      toggle: 'Toggle Key',
      socd: 'SOCD',
      rs: 'Rappy Snappy'
    };
    const kinds = {
      dks: 'DKS',
      mt: 'MT',
      toggle: 'TGL',
      socd: 'SOCD',
      rs: 'RS'
    };
    // The name of a macro is as long as its key allows, all of it is in the hint and in the list below.
    const onKey = (code, l) => {
      const room = Math.max(4, Math.round(Number(l.width) / 8)),
        own = signs[code]?.name;
      return own ? own.length > room ? own.slice(0, room - 1).trim() + '…' : own : cap(code);
    };
    const locked = i => i === 77 ? tx('Fn always stays Fn', 'Fn всегда остаётся Fn') : i === 0 ? tx('Fn + Esc for five seconds resets the keyboard', 'Fn + Esc на пять секунд сбрасывает клавиатуру') : [59, 70, 74, 76].includes(i) ? tx('this key turns the layer on', 'эта клавиша включает слой') : tx('taken by the keyboard itself', 'занята самой клавиатурой');
    // In a layer the key shows what it does there, and below it what is printed on it.
    const inLayer = (i, l) => {
      const k = now[i],
        code = codeOf(i),
        fresh = draft[i] != null,
        open = free.has(i),
        none = code === EMPTY || code === 0;
      return {
        name: none ? '—' : code === k.own && !signs[code] ? '' : onKey(code, l),
        foot: code === k.own ? '' : keyText(i),
        badge: fresh ? '●' : k.unsure ? '?' : '',
        label: tx('Remap ', 'Назначить ') + l.name,
        title: l.name + ' → ' + full(code) + (k.unsure && !fresh ? ' · ' + tx('the keyboard did not confirm it, write it again', 'клавиатура не подтвердила, запишите снова') : '') + (open ? '' : ' · ' + locked(i)),
        disabled: !open,
        dim: !open,
        tone: drag?.over === i && open ? 1 : fresh ? .85 : code !== k.plain ? .5 : undefined
      };
    };
    // What was changed here, or the keys that are chosen: once more, whatever another program has put there.
    const again = (chosen.size ? [...chosen] : keymap.filter(k => k.code !== k.plain || k.unsure).map(k => k.index)).filter(i => free.has(i));
    const view = (i, l) => {
      const k = now[i];
      if (!k) return {
        disabled: true,
        dim: true
      };
      const code = codeOf(i),
        fresh = draft[i] != null,
        other = code !== k.plain || k.parameter !== 0,
        open = free.has(i),
        reason = i === 77 ? tx('Fn always stays Fn', 'Fn всегда остаётся Fn') : taken?.[i] ? tx('has ', 'на ней ') + (why[taken[i]] || taken[i]) : tx('special assignment of another program', 'особое назначение другой программы');
      const mark = signs[code] || byCode[code] ? onKey(code, l) : window.AetherBoog75Key.cap(k.label);
      return {
        name: other && !taken?.[i] ? mark : '',
        foot: taken?.[i] ? kinds[taken[i]] || taken[i] : other ? keyText(i) : '',
        badge: fresh ? '●' : '',
        label: tx('Remap ', 'Назначить ') + l.name,
        title: l.name + ' → ' + (taken?.[i] ? why[taken[i]] || taken[i] : byCode[code] || signs[code] ? full(code) : k.label) + (open ? '' : ' · ' + reason),
        disabled: !open,
        dim: !open,
        tone: drag?.over === i && open ? 1 : fresh ? .85 : other && !taken?.[i] ? .5 : undefined
      };
    };
    const tile = (code, title, extra) => /*#__PURE__*/React.createElement("button", {
      key: code,
      type: "button",
      "data-code": code,
      disabled: busy || !keymap.length || !!extra?.off,
      title: extra?.title || title,
      "aria-pressed": armed === code,
      className: armed === code ? 'on' : '',
      onPointerDown: e => grab(e, code),
      onClick: () => pickTile(code)
    }, title);
    const one = chosen.size === 1 ? now[[...chosen][0]] : null,
      all = GROUPS.filter(([id]) => id === 'macros' && !layer || options.some(o => o.group === id));
    const names = id => words || !['basic', 'function'].includes(id);
    const section = ([id, en, ru]) => {
      const list = found.filter(o => o.group === id),
        ours = id === 'macros' ? mine : [];
      if (words && !list.length && !ours.length) return null;
      return /*#__PURE__*/React.createElement("details", {
        key: id,
        open: words ? true : !shut.has(id),
        "data-group": id,
        className: "a2-group-box"
      }, /*#__PURE__*/React.createElement("summary", {
        onClick: e => {
          e.preventDefault();
          if (!words) setShut(old => {
            const next = new Set(old);
            next.has(id) ? next.delete(id) : next.add(id);
            return next;
          });
        }
      }, tx(en, ru)), /*#__PURE__*/React.createElement("div", {
        className: 'a2-picks' + (names(id) ? ' wide' : ''),
        role: "group",
        "aria-label": tx(en, ru)
      }, list.map(o => tile(o.code, o.code === 0 ? tx(...NOTHING) : names(id) ? lang === 'ru' ? o.ru : o.label : o.cap, signs[o.code] ? {
        off: true,
        title: tx('Used by the macro ', 'Занята макросом ') + '«' + signs[o.code].name + '»'
      } : null)), ours.map(m => tile(m.sign, '▶ ' + m.name, {
        title: tx('Macro', 'Макрос') + ' «' + m.name + '»'
      }))), id === 'macros' && !words && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("p", {
        className: "text-xs mt-2 text-[var(--text-dim)]"
      }, ours.length ? tx('The PC plays a macro, so it works only while Aether is running.', 'Макрос проигрывает компьютер, поэтому он работает, только пока запущен Aether.') : tx('There are no macros yet. Record one, then it appears here.', 'Макросов пока нет. Запишите первый, и он появится здесь.')), /*#__PURE__*/React.createElement("button", {
        type: "button",
        className: buttonClass + ' mt-2',
        onClick: onMacros
      }, ours.length ? tx('Edit macros', 'Изменить макросы') : tx('Create a macro', 'Создать макрос'))));
    };
    return /*#__PURE__*/React.createElement("div", {
      className: "a2-remap"
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-remap-left"
    }, lost, tabs, /*#__PURE__*/React.createElement("div", {
      ref: box,
      onDragStart: e => e.preventDefault()
    }, keymap.length ? /*#__PURE__*/React.createElement(window.AetherBoog75Board, {
      layout: layout,
      label: tx('Key assignments', 'Назначения клавиш'),
      busy: busy,
      selected: chosen,
      onKey: pickKey,
      onArea: (list, add) => setChosen(new Set([...(add ? chosen : []), ...list.filter(i => free.has(i))])),
      onDouble: i => setChosen(new Set(window.AetherBoog75Group(layout, i).filter(k => free.has(k)))),
      onClear: () => {
        setChosen(new Set());
        setArmed(null);
      },
      view: layer ? inLayer : view
    }) : /*#__PURE__*/React.createElement("div", {
      className: "a2-case"
    }, /*#__PURE__*/React.createElement("div", {
      className: "grid place-items-center text-[var(--text-dim)]",
      style: {
        height: 200
      }
    }, tx('Read the assignments first.', 'Сначала считайте назначения.')))), /*#__PURE__*/React.createElement("p", {
      className: 'a2-hint' + (chosen.size || armed != null ? ' on' : ''),
      "data-testid": "remap-hint",
      "data-board-note": ""
    }, armed != null ? `${full(armed)}: ${tx('now click a key of the keyboard', 'теперь щёлкните клавишу на клавиатуре')}` : one ? `${keyText(one.index)}: ${tx('now', 'сейчас')} ${byCode[one.code] || signs[one.code] ? full(one.code) : one.label}. ${tx('Click a new assignment on the right', 'Щёлкните новое назначение в списке')}` : chosen.size ? `${tx('Keys chosen', 'Выбрано клавиш')}: ${chosen.size}. ${tx('Click an assignment for all of them', 'Щёлкните назначение для всех сразу')}` : tx('Drag an assignment onto a key, or click a key and then an assignment', 'Перетащите назначение на клавишу или щёлкните клавишу, а потом назначение')), /*#__PURE__*/React.createElement("div", {
      className: "a2-head"
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-title"
    }, /*#__PURE__*/React.createElement("h1", null, tx('Remap', 'Переназначение')), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('About this screen', 'Об этом экране'),
      text: tx('Every key except Fn can get any assignment from the list. What the keys do together with Fn is set on the other tabs above the keyboard.\n\nA click chooses a key, a second click takes it back. A frame chooses several, a double click a group. A dot marks a key that is not written yet.\n\nChanges are written with one button and read back. The assignments that were there before are saved on this PC, so the last write can be taken back.\n\nKeys with an Advanced Key, SOCD or Rappy Snappy keep their symbol until that is removed.', 'Любая клавиша, кроме Fn, может получить любое назначение из списка. Что клавиши делают вместе с Fn, задаётся на других вкладках над клавиатурой.\n\nЩелчок выбирает клавишу, второй щелчок снимает выбор. Рамкой выбираются несколько, двойным щелчком группа. Точкой отмечена клавиша, которая ещё не записана.\n\nИзменения записываются одной кнопкой и перечитываются. Прежние назначения сохраняются на этом ПК, поэтому последнюю запись можно отменить.\n\nКлавиши с расширенной функцией, SOCD или Rappy Snappy держат своё назначение, пока вы её не уберёте.')
    })), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !connected || !undo || changes.length > 0 || !!writeLock,
      onClick: () => call(layer ? 'layers_undo' : 'undo_remap')
    }, tx('Undo the write', 'Отменить запись')), layer ? /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !connected || !again.length || changes.length > 0 || !!writeLock,
      title: tx('Sends the changed keys of this layer once more, or only the chosen ones', 'Ещё раз отправляет изменённые клавиши этого слоя или только выбранные'),
      onClick: () => call('layers_write', again.map(i => [layer, i, now[i].code])).then(ok => ok && setChosen(new Set()))
    }, tx('Write again', 'Записать снова')) : /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => call('read_keymap')
    }, tx('Read again', 'Прочитать снова'))), /*#__PURE__*/React.createElement("section", {
      className: "a2-apply",
      "data-testid": "remap-bar"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3"
    }, /*#__PURE__*/React.createElement("div", {
      className: "text-sm flex-1 min-w-[200px]"
    }, /*#__PURE__*/React.createElement("b", null, changes.length ? `${tx('Not written yet, keys', 'Ещё не записано, клавиш')}: ${changes.length}` : layer ? tx('No new changes', 'Новых изменений нет') : tx('Same as in the keyboard', 'Как в клавиатуре')), changes.length > 0 && gone.length > 0 && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "mt-1 text-amber-400"
    }, tx('After that no key will send: ', 'После этого ни одна клавиша не будет отправлять: '), gone.map(full).join(', '), ".")), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !changes.length,
      onClick: () => {
        setDraft({});
        setArmed(null);
      }
    }, tx('Discard', 'Сбросить')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: busy || !connected || !changes.length || !!writeLock,
      onClick: () => layer ? call('layers_write', changes.map(([i,, c]) => [layer, i, c])) : call('remap_keys', changes)
    }, tx('Write to the keyboard', 'Записать в клавиатуру')))), /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "data-testid": "remap-moved"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "mr-auto"
    }, tx('Changed keys', 'Изменённые клавиши')), chosen.size > 0 && /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || ![...chosen].some(i => codeOf(i) !== now[i]?.plain),
      onClick: () => plain([...chosen])
    }, tx('Usual for the chosen', 'Обычные для выбранных')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !moved.length,
      onClick: () => plain(moved)
    }, tx('Usual for all', 'Обычные для всех'))), moved.length ? /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-2 mt-3"
    }, moved.map(i => /*#__PURE__*/React.createElement("span", {
      key: i,
      className: 'a2-chip' + (draft[i] != null ? ' new' : '')
    }, /*#__PURE__*/React.createElement("b", null, keyText(i)), " \u2192 ", byCode[codeOf(i)] || signs[codeOf(i)] ? full(codeOf(i)) : now[i].label, /*#__PURE__*/React.createElement("button", {
      type: "button",
      disabled: busy,
      "aria-label": tx('Usual assignment for ', 'Обычное назначение для ') + keyText(i),
      title: tx('Usual assignment', 'Обычное назначение'),
      onClick: () => plain([i])
    }, "\xD7")))) : /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2 text-[var(--text-dim)]"
    }, layer ? tx('None: this layer is as the maker has set it.', 'Таких нет: в этом слое всё, как задал производитель.') : tx('None: every key does what is written on it.', 'Таких нет: каждая клавиша делает то, что на ней написано.')))), /*#__PURE__*/React.createElement("section", {
      className: cardClass + ' a2-remap-list',
      "data-testid": "remap-list"
    }, /*#__PURE__*/React.createElement("input", {
      className: "p-2 w-full",
      type: "search",
      "aria-label": tx('Find an assignment', 'Найти назначение'),
      placeholder: tx('Find: Print Screen, F5…', 'Найти: Print Screen, F5…'),
      value: search,
      onChange: e => setSearch(e.target.value)
    }), /*#__PURE__*/React.createElement("div", {
      className: "a2-remap-scroll"
    }, all.map(section), words && !found.length && !mine.length && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3"
    }, tx('Nothing found.', 'Ничего не найдено.')))), drag && /*#__PURE__*/React.createElement("div", {
      className: "a2-drag",
      "aria-hidden": "true",
      style: {
        left: drag.x,
        top: drag.y
      }
    }, cap(drag.code)));
  }
  window.AetherBoog75Remap = Remap;
  window.AetherBoog75UseMacros = useMacros;
  window.AetherBoog75UseOutputs = useOutputs;
  window.AetherBoog75ThroughMacro = ThroughMacro;
  window.AetherBoog75KeyGroups = GROUPS;
})();