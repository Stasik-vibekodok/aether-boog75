/* Macros (boog75_macros.py): the list, recording in this window, the steps by hand. Keys are recorded only between Record and Stop, and only in this window. */
(() => {
  const {
    useState,
    useEffect,
    useRef
  } = React;
  // KeyboardEvent.code -> the codes of boog75_codes.py, which are those of the keyboard.
  const CODES = {
    Escape: 27,
    Tab: 9,
    CapsLock: 20,
    Backspace: 8,
    Enter: 13,
    Space: 32,
    ShiftLeft: 160,
    ShiftRight: 161,
    ControlLeft: 162,
    ControlRight: 163,
    AltLeft: 164,
    AltRight: 165,
    MetaLeft: 91,
    MetaRight: 92,
    ContextMenu: 93,
    ArrowUp: 38,
    ArrowDown: 40,
    ArrowLeft: 37,
    ArrowRight: 39,
    PrintScreen: 42,
    ScrollLock: 145,
    Pause: 19,
    Insert: 45,
    Delete: 46,
    Home: 36,
    End: 35,
    PageUp: 33,
    PageDown: 34,
    NumLock: 144,
    NumpadDecimal: 110,
    NumpadDivide: 111,
    NumpadMultiply: 106,
    NumpadSubtract: 109,
    NumpadAdd: 107,
    NumpadEnter: 108,
    Minus: 189,
    Equal: 187,
    BracketLeft: 219,
    BracketRight: 221,
    Backslash: 220,
    Semicolon: 186,
    Quote: 222,
    Backquote: 192,
    Comma: 188,
    Period: 190,
    Slash: 191,
    AudioVolumeMute: 173,
    AudioVolumeDown: 174,
    AudioVolumeUp: 175,
    MediaTrackNext: 176,
    MediaTrackPrevious: 177,
    MediaStop: 178,
    MediaPlayPause: 179
  };
  for (let i = 0; i < 26; i++) CODES['Key' + String.fromCharCode(65 + i)] = 65 + i;
  for (let i = 0; i < 10; i++) {
    CODES['Digit' + i] = 48 + i;
    CODES['Numpad' + i] = 96 + i;
  }
  for (let i = 1; i <= 24; i++) CODES['F' + i] = 111 + i;
  window.AetherBoog75DomCodes = CODES;
  const WHEEL = [7, 10, 11, 12];
  const empty = () => ({
    name: '',
    mode: 'once',
    gap: 50,
    times: 1,
    steps: []
  });
  const toFile = (name, text) => {
    const url = URL.createObjectURL(new Blob([text], {
        type: 'application/json'
      })),
      a = document.createElement('a');
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  };

  // A press followed at once by its own release is one tap.
  const joined = steps => {
    const out = [];
    for (const s of steps) {
      const last = out[out.length - 1];
      if (s.do === 'up' && last?.do === 'down' && last.key === s.key) out[out.length - 1] = {
        do: 'tap',
        key: s.key
      };else out.push(s);
    }
    return out;
  };
  // events: [ms, code, down]. pauses: 'as' recorded, 'even' ms between keys, 'none'.
  const fromEvents = (events, pauses, ms) => {
    const plain = [],
      held = new Set();
    let last = null;
    for (const [at, key, down] of events) {
      if (!down && !held.has(key)) continue;
      if (last !== null && pauses === 'as' && at - last >= 1) plain.push({
        do: 'wait',
        ms: Math.min(60000, Math.round(at - last))
      });
      last = at;
      down ? held.add(key) : held.delete(key);
      plain.push({
        do: down ? 'down' : 'up',
        key
      });
    }
    for (const key of [...held].reverse()) plain.push({
      do: 'up',
      key
    });
    if (pauses === 'as') return plain;
    const taps = joined(plain);
    return pauses === 'none' ? taps : taps.flatMap((s, i) => i ? [{
      do: 'wait',
      ms
    }, s] : [s]);
  };
  function Macros({
    lang,
    keymap,
    options,
    bindings = [],
    keyText,
    buttonClass,
    cardClass,
    onAssign
  }) {
    const tx = (en, ru) => lang === 'ru' ? ru : en;
    const [state, ask, able] = window.AetherBoog75UseMacros(1000);
    const [id, setId] = useState(null),
      [draft, setDraft] = useState(null),
      [error, setError] = useState(''),
      [note, setNote] = useState(''),
      [sure, setSure] = useState(false),
      [at, setAt] = useState(null),
      [news, setNews] = useState('');
    const [recording, setRecording] = useState(false),
      [count, setCount] = useState(0),
      [pauses, setPauses] = useState('as'),
      [even, setEven] = useState(30);
    const [code, setCode] = useState(65),
      [wait, setWait] = useState(100),
      [text, setText] = useState(''),
      [tryText, setTryText] = useState('');
    const events = useRef([]),
      field = useRef(null),
      list = useRef(null);
    const why = (name, text) => /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx(`What is “${name}”?`, `Что такое «${name}»?`),
      text: text
    });
    const saved = state?.macros.find(m => m.id === id) || null;
    const clean = m => m && JSON.stringify({
      name: m.name,
      mode: m.mode,
      gap: m.gap,
      times: m.mode === 'once' ? m.times || 1 : 1,
      steps: m.steps
    });
    const dirty = !!draft && clean(draft) !== (saved ? clean(saved) : clean(empty()));
    const names = Object.fromEntries(options.map(o => [o.code, lang === 'ru' ? o.ru : o.label]));
    const say = s => s.do === 'wait' ? `${s.ms} ${tx('ms', 'мс')}` : s.do === 'text' ? `«${s.text}»` : names[s.key] || '#' + s.key;
    const verbs = {
      tap: tx('Press and let go', 'Нажать и отпустить'),
      down: tx('Press', 'Нажать'),
      up: tx('Let go', 'Отпустить'),
      wait: tx('Pause', 'Пауза'),
      text: tx('Type', 'Напечатать')
    };
    const open = m => {
      setId(m?.id ?? null);
      setDraft(m ? {
        name: m.name,
        mode: m.mode,
        gap: m.gap,
        times: m.times || 1,
        steps: m.steps
      } : {
        ...empty(),
        name: tx('Macro ', 'Макрос ') + ((state?.macros.length || 0) + 1)
      });
      setError('');
      setNote('');
      setSure(false);
      setAt(null);
    };
    const patch = v => {
      setDraft(d => ({
        ...d,
        ...v
      }));
      setNote('');
      setError('');
    };
    const insert = steps => {
      const i = at == null ? draft.steps.length : at + 1,
        next = [...draft.steps.slice(0, i), ...steps, ...draft.steps.slice(i)];
      patch({
        steps: next
      });
      setAt(at == null ? null : at + steps.length);
      if (at == null) requestAnimationFrame(() => list.current?.scrollTo(0, 1e6));
    };
    const move = (i, to) => {
      const s = [...draft.steps],
        [one] = s.splice(i, 1);
      s.splice(to, 0, one);
      patch({
        steps: s
      });
      setAt(to);
      if (Math.abs(to - i) > 1) requestAnimationFrame(() => list.current?.scrollTo(0, to ? 1e6 : 0));
    };
    const upload = async () => {
      setNews('');
      const r = await ask('macros_export', null);
      if (r?.ok) toFile('Aether-macros.json', r.text);else setNews(explain(r?.error));
    };
    const download = async e => {
      const f = e.target.files[0];
      e.target.value = '';
      if (!f) return;
      setNews('');
      const r = f.size > 8e6 ? {
        error: 'not a file'
      } : await ask('macros_import', await f.text());
      setNews(r?.ok ? tx(`Added: ${r.added}`, `Добавлено: ${r.added}`) + (r.had ? tx(`, already here: ${r.had}`, `, уже были: ${r.had}`) : '') + '.' : explain(r?.error));
    };
    // Between Record and Stop every key belongs to the recording, also Tab, Escape and Ctrl+W.
    useEffect(() => {
      if (!recording) return;
      const key = e => {
        e.preventDefault();
        e.stopPropagation();
        if (e.repeat) return;
        const k = CODES[e.code];
        if (!k) return;
        const t = performance.now(),
          down = e.type === 'keydown';
        if (!down && k === 42 && !events.current.some(x => x[1] === 42 && x[0] > t - 2000 && x[2])) events.current.push([t, 42, true]); // Windows tells the page only of the release of Print Screen
        events.current.push([t, k, down]);
        setCount(events.current.filter(x => x[2]).length);
      };
      const away = () => finish();
      window.addEventListener('keydown', key, true);
      window.addEventListener('keyup', key, true);
      window.addEventListener('blur', away);
      return () => {
        window.removeEventListener('keydown', key, true);
        window.removeEventListener('keyup', key, true);
        window.removeEventListener('blur', away);
      };
    }, [recording]);
    const finish = () => {
      setRecording(false);
      const steps = fromEvents(events.current, pauses, even);
      events.current = [];
      if (steps.length) setDraft(d => {
        const all = [...d.steps, ...steps],
          most = state?.steps || 300;
        if (all.length > most) setError(tx(`Only the first ${most} steps fit.`, `Поместились только первые шаги, их ${most}.`));
        return {
          ...d,
          steps: all.slice(0, most)
        };
      });
    };
    const start = () => {
      events.current = [];
      setCount(0);
      setAt(null);
      setNote('');
      setError('');
      document.activeElement?.blur?.();
      setRecording(true);
    };
    const save = async () => {
      const m = {
          ...draft,
          name: draft.name.trim()
        },
        r = await ask('macros_put', m, id);
      if (!r?.ok) {
        setError(explain(r?.error));
        return null;
      }
      setId(r.number);
      setDraft(m);
      setNote(tx('Saved.', 'Сохранено.'));
      setError('');
      return r.number;
    };
    const explain = e => lang !== 'ru' ? e : /There is room/.test(e) ? `Макросов может быть не больше ${state?.most}. Сначала удалите лишний.` : /name of a macro/.test(e) ? 'Дайте макросу имя, до 40 знаков.' : /needs 1 to/.test(e) ? 'Добавьте хотя бы один шаг.' : /ten minutes/.test(e) ? 'Паузы вместе не должны быть длиннее десяти минут.' : /does not exist/.test(e) ? 'Этого макроса уже нет.' : /not a file/.test(e) ? 'Это не файл с макросами Aether, или он повреждён. Ничего не добавлено.' : /The file has/.test(e) ? `Новых макросов в файле ${e.match(/\d+/g)[0]}, а места осталось на ${e.match(/\d+/g)[1]}. Ничего не добавлено.` : 'Aether не принял макрос: ' + e;
    const test = async () => {
      let n = id;
      if (dirty || !saved) {
        n = await save();
        if (n == null) return;
      }
      setTryText('');
      field.current?.focus();
      setTimeout(() => ask('macros_test', n), 250);
    };
    const keysOf = m => [...keymap.filter(k => k.code === m.sign && !k.parameter).map(k => keyText(k.index)), ...bindings.filter(r => r.hold === m.sign || r.tap === m.sign || r.actions?.some(a => a.code === m.sign)).map(r => `${keyText(r.target)} (${r.kind === 'mt' ? 'Mod Tap' : 'DKS'}${r.off ? tx(', off', ', выключено') : ''})`)];
    if (!able) return /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('Macros need the Aether program.', 'Макросам нужна сама программа Aether.')));
    const busyKeys = saved ? keysOf(saved) : [],
      running = saved && state.running.includes(saved.id),
      most = state?.steps || 300;
    const modes = [['once', tx('Once or N times', 'Раз или N раз')], ['hold', tx('While held', 'Пока держу')], ['toggle', tx('On and off', 'Вкл. и выкл.')]];
    return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "a2-head"
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-title"
    }, /*#__PURE__*/React.createElement("h1", null, tx('Macros', 'Макросы')), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('About this screen', 'Об этом экране'),
      text: tx('A macro plays key presses, mouse clicks, pauses and text from one key.\n\nThe PC plays it, not the keyboard: it works only while Aether is running, also from the tray. The key itself gets one of F14–F24 as a sign.\n\nA macro that plays several times stops when its key is pressed again.\n\nWindows does not let Aether press keys in a program that was started as administrator. Some online games forbid macros or take them for cheating, look at the rules of the game first.\n\nThe steps are kept in a file on this PC without encryption. Do not put passwords there.', 'Макрос проигрывает с одной клавиши нажатия, щелчки мыши, паузы и текст.\n\nПроигрывает его компьютер, а не клавиатура: макрос работает, только пока запущен Aether, в том числе из трея. Сама клавиша получает служебное назначение от F14 до F24.\n\nМакрос, который играет несколько раз, останавливается вторым нажатием своей клавиши.\n\nWindows не даёт Aether нажимать клавиши в программах, запущенных от имени администратора. Некоторые сетевые игры запрещают макросы или считают их читами, сначала посмотрите правила игры.\n\nШаги лежат в файле на этом ПК без шифрования. Пароли туда не записывайте.')
    })), /*#__PURE__*/React.createElement("span", {
      className: "text-sm"
    }, tx('Macros work', 'Макросы работают')), /*#__PURE__*/React.createElement(window.AetherBoog75Switch, {
      label: tx('Macros work', 'Макросы работают'),
      checked: !!state?.on,
      disabled: !state || recording,
      onChange: on => ask('macros_switch', on)
    })), state?.on && state.macros.length > 0 && !state.listening && /*#__PURE__*/React.createElement("section", {
      role: "alert",
      className: cardClass
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('Aether does not hear the keys of this keyboard now, so macros do not start.', 'Сейчас Aether не слышит клавиш этой клавиатуры, поэтому макросы не запускаются.'))), /*#__PURE__*/React.createElement("div", {
      className: "a2-macros"
    }, /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex items-center gap-2"
    }, /*#__PURE__*/React.createElement("h2", null, tx('List', 'Список')), /*#__PURE__*/React.createElement("span", {
      className: "mr-auto"
    }, why(tx('List', 'Список'), tx('Every macro is played by its key. The line under its name says how it plays and on which keys it is. ▶ after the name: it is playing now.\n\n“Save to a file” puts all macros into one file, for another PC or to keep. “Add from a file” adds those that are not here yet and changes none of yours.', 'Каждый макрос играет своя клавиша. Под именем написано, как он играет и на каких клавишах стоит. ▶ после имени: макрос играет прямо сейчас.\n\n«Сохранить в файл» кладёт все макросы в один файл, для другого компьютера или про запас. «Добавить из файла» добавляет те, которых здесь ещё нет, а ваши не меняет.'))), /*#__PURE__*/React.createElement("span", {
      className: "text-sm text-[var(--text-dim)]"
    }, state?.macros.length || 0, " / ", state?.most || 11)), /*#__PURE__*/React.createElement("div", {
      className: "grid gap-2 mt-3",
      "data-testid": "macro-list"
    }, (state?.macros || []).map(m => {
      const on = keysOf(m);
      return /*#__PURE__*/React.createElement("div", {
        key: m.id,
        className: 'a2-fx-layer' + (m.id === id && draft ? ' on' : '')
      }, /*#__PURE__*/React.createElement("button", {
        type: "button",
        className: "a2-fx-pick",
        "aria-pressed": m.id === id && !!draft,
        disabled: recording,
        onClick: () => {
          if (!dirty || id === m.id) open(m);else if (sure === 'leave') open(m);else setSure('leave');
        }
      }, /*#__PURE__*/React.createElement("span", null, /*#__PURE__*/React.createElement("b", null, m.name, state.running.includes(m.id) ? ' ▶' : ''), /*#__PURE__*/React.createElement("small", null, m.times > 1 ? `${m.times} ×` : m.mode === 'once' ? tx('Once', 'Один раз') : modes.find(x => x[0] === m.mode)[1], " \xB7 ", on.length ? tx('key ', 'клавиша ') + on.join(', ') : keymap.length ? tx('not on a key yet', 'ещё не на клавише') : tx('keyboard not read', 'клавиатура не считана')))));
    })), !state?.macros.length && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2 text-[var(--text-dim)]"
    }, tx('None yet.', 'Пока ни одного.')), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass + (draft ? '' : ' go') + ' mt-3',
      disabled: !state || recording || state.macros.length >= state.most,
      onClick: () => {
        if (!dirty || sure === 'leave') open(null);else setSure('leave');
      }
    }, tx('New macro', 'Новый макрос')), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: recording || !state?.macros.length,
      onClick: upload
    }, tx('Save to a file', 'Сохранить в файл')), /*#__PURE__*/React.createElement("label", {
      className: buttonClass + ' inline-block',
      style: {
        position: 'relative',
        cursor: 'pointer'
      }
    }, tx('Add from a file', 'Добавить из файла'), /*#__PURE__*/React.createElement("input", {
      "data-testid": "macro-file",
      type: "file",
      accept: ".json,application/json",
      "aria-label": tx('Add from a file', 'Добавить из файла'),
      disabled: !state || recording,
      style: {
        position: 'absolute',
        inset: 0,
        width: '100%',
        opacity: 0,
        cursor: 'pointer'
      },
      onChange: download
    }))), news && /*#__PURE__*/React.createElement("p", {
      role: "status",
      className: "text-sm mt-2",
      "data-testid": "macro-news"
    }, news), sure === 'leave' && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "text-sm mt-2 text-amber-400"
    }, tx('This macro is not saved. Click once more to drop the changes.', 'Этот макрос не сохранён. Щёлкните ещё раз, чтобы бросить изменения.'))), draft ? /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "data-testid": "macro-editor"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-end gap-3"
    }, /*#__PURE__*/React.createElement("label", {
      className: "text-sm flex-1 min-w-[180px]"
    }, tx('Name', 'Имя'), /*#__PURE__*/React.createElement("input", {
      "aria-label": tx('Name of the macro', 'Имя макроса'),
      maxLength: 40,
      className: "w-full p-2 mt-1",
      value: draft.name,
      disabled: recording,
      onChange: e => patch({
        name: e.target.value
      })
    })), /*#__PURE__*/React.createElement("div", {
      className: "text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "flex items-center gap-2 mb-1"
    }, tx('How it plays', 'Как играет'), why(tx('How it plays', 'Как играет'), tx('Once or N times: one press plays the macro as many times as you set.\n\nWhile held: again and again until you let go of the key.\n\nOn and off: the first press starts it, the second stops it. The key need not be held.', 'Раз или N раз: одно нажатие играет макрос столько раз, сколько вы задали.\n\nПока держу: снова и снова, пока вы не отпустите клавишу.\n\nВкл. и выкл.: первое нажатие запускает, второе останавливает. Держать клавишу не нужно.'))), /*#__PURE__*/React.createElement(window.AetherBoog75Tabs, {
      label: tx('How it plays', 'Как играет'),
      value: draft.mode,
      disabled: recording,
      onChange: mode => patch({
        mode
      }),
      items: modes
    })), draft.mode === 'once' && /*#__PURE__*/React.createElement("div", {
      className: "text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "flex items-center gap-2 mb-1"
    }, /*#__PURE__*/React.createElement("label", {
      htmlFor: "macro-times"
    }, tx('How many times', 'Сколько раз')), why(tx('How many times', 'Сколько раз'), tx('How many times one press plays the macro, up to 1000. To stop earlier, press its key again.', 'Сколько раз подряд одно нажатие играет макрос, до 1000. Чтобы остановить раньше, нажмите его клавишу ещё раз.'))), /*#__PURE__*/React.createElement("input", {
      id: "macro-times",
      type: "number",
      className: "a2-num block",
      min: 1,
      max: state?.times || 1000,
      value: draft.times,
      disabled: recording,
      onChange: e => patch({
        times: Math.min(state?.times || 1000, Math.max(1, Math.round(Number(e.target.value)) || 1))
      })
    })), (draft.mode !== 'once' || draft.times > 1) && /*#__PURE__*/React.createElement("div", {
      className: "text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "flex items-center gap-2 mb-1"
    }, /*#__PURE__*/React.createElement("label", {
      htmlFor: "macro-gap"
    }, tx('Pause between rounds, ms', 'Пауза между повторами, мс')), why(tx('Pause between rounds', 'Пауза между повторами'), tx('The rest between the end of one round and the start of the next, 10 to 10000 ms. 1000 ms is one second. If a program misses letters, make it longer.', 'Отдых между концом одного повтора и началом следующего, от 10 до 10000 мс. 1000 мс это секунда. Если программа теряет буквы, сделайте паузу длиннее.'))), /*#__PURE__*/React.createElement("input", {
      id: "macro-gap",
      type: "number",
      className: "a2-num block",
      min: 10,
      max: 10000,
      value: draft.gap,
      onChange: e => patch({
        gap: Math.min(10000, Math.max(10, Math.round(Number(e.target.value)) || 10))
      })
    }))), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3 mt-4"
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass + ' go',
      onClick: recording ? finish : start
    }, recording ? tx('■ Stop', '■ Остановить') : tx('● Record keys', '● Записать нажатия')), !recording && why(tx('Record keys', 'Записать нажатия'), tx('Click “Record keys”, press the keys the way you want them, then click “Stop”. They appear in the list of steps below.\n\n“Pauses” says what happens to the time between your presses. As I press: your own speed. All the same: one pause everywhere, you set it. None: as fast as possible, some games miss such presses.\n\nOnly this window hears the keys, and only until “Stop”.', 'Нажмите «Записать нажатия», нажимайте клавиши так, как нужно, потом «Остановить». Нажатия появятся ниже, в списке шагов.\n\n«Паузы»: что делать со временем между вашими нажатиями. Как нажимаю: ваша скорость. Все одинаковые: везде одна пауза, её задаёте вы. Без пауз: как можно быстрее, некоторые игры такие нажатия пропускают.\n\nКлавиши слышит только это окно и только до «Остановить».')), recording ? /*#__PURE__*/React.createElement("b", {
      role: "status",
      className: "text-sm"
    }, tx('Recording, press the keys. Presses', 'Идёт запись, нажимайте клавиши. Нажатий'), ": ", count) : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("label", {
      className: "text-sm flex items-center gap-2"
    }, tx('Pauses', 'Паузы'), /*#__PURE__*/React.createElement("select", {
      className: "p-2",
      value: pauses,
      onChange: e => setPauses(e.target.value)
    }, /*#__PURE__*/React.createElement("option", {
      value: "as"
    }, tx('as I press', 'как нажимаю')), /*#__PURE__*/React.createElement("option", {
      value: "even"
    }, tx('all the same', 'все одинаковые')), /*#__PURE__*/React.createElement("option", {
      value: "none"
    }, tx('none', 'без пауз')))), pauses === 'even' && /*#__PURE__*/React.createElement("label", {
      className: "text-sm flex items-center gap-2"
    }, /*#__PURE__*/React.createElement("input", {
      type: "number",
      "aria-label": tx('Pause, ms', 'Пауза, мс'),
      className: "a2-num",
      min: 1,
      max: 60000,
      value: even,
      onChange: e => setEven(Math.min(60000, Math.max(1, Math.round(Number(e.target.value)) || 1)))
    }), tx('ms', 'мс')))), !recording && draft.steps.length > 1 && /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2 mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("b", null, tx('Steps', 'Шаги')), why(tx('Steps', 'Шаги'), tx('The macro plays the steps from top to bottom. ↑ and ↓ move a step, × deletes it.\n\nClick a step to choose it. New steps then go right after it, and “To the top” and “To the bottom” move it far at once. Click it again to let it go.', 'Макрос играет шаги сверху вниз. ↑ и ↓ двигают шаг, × удаляет его.\n\nЩёлкните шаг, чтобы выбрать его. Тогда новые шаги встанут сразу после него, а «В начало» и «В конец» перенесут его далеко. Щёлкните ещё раз, чтобы снять выбор.')), /*#__PURE__*/React.createElement("span", {
      className: "mr-auto text-[var(--text-dim)]"
    }, at == null ? tx('Click a step to move it far or to put new steps after it.', 'Щёлкните шаг, чтобы перенести его далеко или вставить новые шаги после него.') : tx('Chosen step: ', 'Выбран шаг: ') + (at + 1)), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: !at,
      onClick: () => move(at, 0)
    }, tx('To the top', 'В начало')), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: at == null || at === draft.steps.length - 1,
      onClick: () => move(at, draft.steps.length - 1)
    }, tx('To the bottom', 'В конец'))), /*#__PURE__*/React.createElement("div", {
      ref: list,
      className: "a2-steps mt-4",
      role: "list",
      "aria-label": tx('Steps', 'Шаги')
    }, draft.steps.map((s, i) => /*#__PURE__*/React.createElement("div", {
      key: i,
      role: "listitem",
      className: 'a2-step' + (at === i ? ' on' : '')
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-step-pick",
      disabled: recording,
      "aria-pressed": at === i,
      title: tx('New steps go after the chosen one', 'Новые шаги встанут после выбранного'),
      onClick: () => setAt(at === i ? null : i)
    }, /*#__PURE__*/React.createElement("small", null, i + 1), /*#__PURE__*/React.createElement("span", null, verbs[s.do]), s.do !== 'wait' && /*#__PURE__*/React.createElement("b", null, say(s))), s.do === 'wait' && /*#__PURE__*/React.createElement("label", {
      className: "text-sm flex items-center gap-1"
    }, /*#__PURE__*/React.createElement("input", {
      type: "number",
      className: "a2-num",
      "aria-label": tx('Pause, step ', 'Пауза, шаг ') + (i + 1),
      min: 1,
      max: 60000,
      value: s.ms,
      disabled: recording,
      onChange: e => patch({
        steps: draft.steps.map((x, n) => n === i ? {
          do: 'wait',
          ms: Math.min(60000, Math.max(1, Math.round(Number(e.target.value)) || 1))
        } : x)
      })
    }), tx('ms', 'мс')), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-step-tool",
      "aria-label": tx('Up, step ', 'Выше, шаг ') + (i + 1),
      disabled: recording || !i,
      onClick: () => move(i, i - 1)
    }, "\u2191"), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-step-tool",
      "aria-label": tx('Down, step ', 'Ниже, шаг ') + (i + 1),
      disabled: recording || i === draft.steps.length - 1,
      onClick: () => move(i, i + 1)
    }, "\u2193"), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-step-tool",
      "aria-label": tx('Delete step ', 'Удалить шаг ') + (i + 1),
      disabled: recording,
      onClick: () => {
        patch({
          steps: draft.steps.filter((_, n) => n !== i)
        });
        setAt(null);
      }
    }, "\xD7"))), !draft.steps.length && /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)] p-2"
    }, tx('Record keys, or add steps below.', 'Запишите нажатия или добавьте шаги ниже.'))), !recording && /*#__PURE__*/React.createElement("div", {
      className: "grid gap-3 mt-3 text-sm"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2"
    }, /*#__PURE__*/React.createElement("span", {
      className: "a2-step-kind"
    }, tx('Key', 'Клавиша')), why(tx('Key', 'Клавиша'), tx('First choose a key in the list, then click what to do with it. One click adds one step.\n\nPress and let go: an ordinary tap.\nPress: the key goes down and stays down.\nLet go: the key goes up.\n\nA big K, for example: Left Shift “Press”, K “Press and let go”, Left Shift “Let go”. Choose the key in the list every time, it does not change by itself.\n\nShift, Ctrl or Alt held by a macro counts for the whole PC, for what you type yourself too. What is still down at the end Aether lets go.', 'Сначала выберите клавишу в списке, потом щёлкните, что с ней сделать. Один щелчок добавляет один шаг.\n\nНажать и отпустить: обычное короткое нажатие.\nНажать: клавиша опускается и остаётся нажатой.\nОтпустить: клавиша поднимается.\n\nНапример, большая K: Left Shift «Нажать», K «Нажать и отпустить», Left Shift «Отпустить». Клавишу в списке каждый раз выбирайте заново, сама она не меняется.\n\nShift, Ctrl или Alt, зажатые макросом, действуют на весь компьютер, и на то, что вы печатаете сами. Что осталось нажатым в конце, Aether отпустит.')), /*#__PURE__*/React.createElement("select", {
      className: "p-2",
      "aria-label": tx('Key for the step', 'Клавиша для шага'),
      value: code,
      onChange: e => setCode(Number(e.target.value))
    }, window.AetherBoog75KeyGroups.filter(g => !['macros', 'off'].includes(g[0])).map(([g, en, ru]) => /*#__PURE__*/React.createElement("optgroup", {
      key: g,
      label: tx(en, ru)
    }, options.filter(o => o.group === g).map(o => /*#__PURE__*/React.createElement("option", {
      key: o.code,
      value: o.code
    }, lang === 'ru' ? o.ru : o.label))))), ['tap', 'down', 'up'].filter(d => d === 'tap' || !WHEEL.includes(code)).map(d => /*#__PURE__*/React.createElement("button", {
      key: d,
      type: "button",
      className: buttonClass,
      disabled: draft.steps.length >= most,
      onClick: () => insert([{
        do: d,
        key: code
      }])
    }, WHEEL.includes(code) ? tx('Turn', 'Повернуть') : verbs[d]))), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2"
    }, /*#__PURE__*/React.createElement("span", {
      className: "a2-step-kind"
    }, tx('Pause', 'Пауза')), why(tx('Pause', 'Пауза'), tx('Waits before the next step. 1000 ms is one second, 60000 ms is the most for one step.', 'Ждёт перед следующим шагом. 1000 мс это секунда, самое большее для одного шага 60000 мс.')), /*#__PURE__*/React.createElement("input", {
      type: "number",
      "aria-label": tx('New pause, ms', 'Новая пауза, мс'),
      className: "a2-num",
      min: 1,
      max: 60000,
      value: wait,
      onChange: e => setWait(e.target.value)
    }), tx('ms', 'мс'), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: draft.steps.length >= most || !(Number(wait) >= 1 && Number(wait) <= 60000),
      onClick: () => insert([{
        do: 'wait',
        ms: Math.round(Number(wait))
      }])
    }, tx('Add a pause', 'Добавить паузу'))), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2"
    }, /*#__PURE__*/React.createElement("span", {
      className: "a2-step-kind"
    }, tx('Text', 'Текст')), why(tx('Text', 'Текст'), tx('Types the whole line as one step, in any language, whatever layout is on. Up to 500 characters. Enter is a step of its own: choose it in “Key”.', 'Печатает всю строку одним шагом, на любом языке, какая бы раскладка ни была включена. До 500 знаков. Enter это отдельный шаг: выберите его в «Клавиша».')), /*#__PURE__*/React.createElement("input", {
      type: "text",
      "aria-label": tx('Text to type', 'Текст, который напечатать'),
      className: "p-2 flex-1 min-w-[180px]",
      maxLength: 500,
      value: text,
      onChange: e => setText(e.target.value)
    }), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: draft.steps.length >= most || !text,
      onClick: () => {
        insert([{
          do: 'text',
          text
        }]);
        setText('');
      }
    }, tx('Add text', 'Добавить текст')))), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2 mt-4 pt-3 border-t border-[var(--line)]"
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass + ' go',
      disabled: recording || !dirty || !draft.steps.length || !draft.name.trim(),
      onClick: save
    }, tx('Save', 'Сохранить')), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: recording || !saved || dirty,
      onClick: () => onAssign(saved.sign)
    }, busyKeys.length ? tx('Put on another key', 'Назначить ещё на клавишу') : tx('Put on a key', 'Назначить на клавишу')), running ? /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      onClick: () => ask('macros_quiet')
    }, tx('Stop', 'Остановить')) : /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: recording || !draft.steps.length || !draft.name.trim(),
      onClick: test
    }, tx('Try it here', 'Проверить здесь')), saved && (sure === 'drop' ? /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      onClick: async () => {
        const r = await ask('macros_drop', id);
        if (r?.ok) {
          setDraft(null);
          setId(null);
          setSure(false);
        } else setError(explain(r?.error));
      }
    }, tx('Yes, delete', 'Да, удалить')), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      onClick: () => setSure(false)
    }, tx('Cancel', 'Отмена'))) : /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: recording,
      onClick: () => setSure('drop')
    }, tx('Delete', 'Удалить'))), !recording && why(tx('Put on a key', 'Назначить на клавишу'), tx('1. “Save” keeps the macro on this PC. No key plays it yet.\n2. “Put on a key” opens “Remap”. Choose the key there and click “Write to the keyboard”.\n\n“Try it here” saves the macro and plays one round into the field below, no key is needed.\n\nA macro that is already on a key changes at once with “Save”, nothing is written to the keyboard again.', '1. «Сохранить» оставляет макрос на этом компьютере. Клавиша его пока не играет.\n2. «Назначить на клавишу» открывает «Переназначение». Выберите там клавишу и нажмите «Записать в клавиатуру».\n\n«Проверить здесь» сохраняет макрос и играет его один раз в поле ниже, клавиша для этого не нужна.\n\nЕсли макрос уже стоит на клавише, после «Сохранить» он сразу играет по-новому, в клавиатуру ничего писать не надо.')), /*#__PURE__*/React.createElement("span", {
      role: "status",
      className: "text-sm"
    }, error ? /*#__PURE__*/React.createElement("span", {
      className: "text-amber-400"
    }, error) : dirty ? tx('Not saved yet', 'Ещё не сохранено') : note)), sure === 'drop' && busyKeys.length > 0 && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "text-sm mt-2 text-amber-400"
    }, tx('This macro is on the key ', 'Этот макрос стоит на клавише '), busyKeys.join(', '), tx('. After deleting give that key another assignment on the Remap screen.', '. После удаления дайте ей другое назначение на экране «Переназначение».')), /*#__PURE__*/React.createElement("label", {
      className: "text-sm block mt-3"
    }, tx('Field for trying', 'Поле для проверки'), /*#__PURE__*/React.createElement("textarea", {
      ref: field,
      "aria-label": tx('Field for trying', 'Поле для проверки'),
      rows: 2,
      className: "w-full p-2 mt-1",
      value: tryText,
      onChange: e => setTryText(e.target.value)
    }))) : /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('Choose a macro from the list or create a new one.', 'Выберите макрос из списка или создайте новый.')))));
  }
  window.AetherBoog75Macros = Macros;
  window.AetherBoog75MacroSteps = fromEvents;
})();