/* Live depth of all keys. Reads only while this screen is open and visible. */
(() => {
  const {
    useState,
    useEffect
  } = React;
  const problems = {
    offline: ['Keyboard not found. Waiting for it to be connected.', 'Клавиатура не найдена. Жду подключения.'],
    firmware: ['This keyboard did not confirm firmware R104 or newer, so its depth cannot be read.', 'Клавиатура не подтвердила прошивку R104 или новее, поэтому глубину прочитать нельзя.'],
    depth: ['The keyboard does not report key depth.', 'Клавиатура не сообщает глубину клавиш.'],
    stale: ['No fresh depth from the keyboard. Waiting…', 'Клавиатура не присылает свежую глубину. Жду…'],
    link: ['No answer from the keyboard. Trying again…', 'Клавиатура не ответила. Пробую ещё раз…']
  };
  const GREEN = '#27a35a';
  // What the keyboard decided, from the events it sent to Windows. `last`: the depth read before the press and the one after it.
  // Without `low` the key was as deep before. Without `high` it was let go before the depth could be read.
  // Keep the keyboard and the result below it stationary when the reading changes.
  // One pixel covers fractional line-height rounding at 85% and 115% zoom.
  const pressStyle = {
    minHeight: 'calc(2lh + 1px)',
    fontVariantNumeric: 'tabular-nums'
  };
  function Boog75LastPress({
    last,
    mark,
    name,
    lang
  }) {
    const tx = p => p[lang === 'ru' ? 1 : 0],
      mm = v => v.toFixed(v === .15 ? 2 : 1).replace('.', lang === 'ru' ? ',' : '.');
    if (!last) return /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3",
      "data-testid": "last-press",
      style: pressStyle
    }, tx(['Press a key slowly to see its actuation depth.', 'Медленно нажмите клавишу, чтобы увидеть глубину срабатывания.']));
    const set = mark?.(last.key),
      known = last.high != null;
    return /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3",
      "data-testid": "last-press",
      style: pressStyle
    }, tx(known ? ['Last press: ', 'Последнее срабатывание: '] : ['Quick tap: ', 'Короткое нажатие: ']), /*#__PURE__*/React.createElement("b", null, name(last.key)), known ? /*#__PURE__*/React.createElement(React.Fragment, null, ", ", last.low == null ? tx(['no deeper than ', 'не глубже ']) : /*#__PURE__*/React.createElement(React.Fragment, null, tx(['between ', 'между ']), /*#__PURE__*/React.createElement("b", null, mm(last.low / 10)), tx([' and ', ' и '])), /*#__PURE__*/React.createElement("b", null, mm(last.high / 10)), tx([' mm', ' мм'])) : tx([', depth unavailable.', ', глубина не измерена.']), Number.isFinite(set) && /*#__PURE__*/React.createElement("span", {
      className: "block"
    }, tx(['First press point: ', 'Порог первого нажатия: ']), /*#__PURE__*/React.createElement("b", null, mm(set), tx([' mm', ' мм']))));
  }
  window.AetherBoog75LastPress = Boog75LastPress;
  window.AetherBoog75On = GREEN;
  function Boog75Depth({
    buttonClass,
    cardClass,
    lang,
    mark,
    note,
    paused
  }) {
    const layout = window.AetherBoog75PreviewLayout,
      tx = p => p[lang === 'ru' ? 1 : 0];
    const [depths, setDepths] = useState(null),
      [most, setMost] = useState(() => Array(81).fill(0)),
      [problem, setProblem] = useState(null),
      [acts, setActs] = useState({
        on: [],
        last: null,
        keys: true
      });
    const api = typeof window.pywebview?.api?.key_depth === 'function';
    const mm = v => (v / 10).toFixed(1).replace('.', lang === 'ru' ? ',' : '.');
    useEffect(() => {
      if (paused) {
        setDepths(null);
        setActs({
          on: [],
          last: null,
          keys: true
        });
        setProblem(null);
        return;
      }
      if (!api) return;
      let alive = true,
        timer = 0;
      const poll = async () => {
        let wait = 75;
        if (document.hidden) wait = 500;else try {
          const r = await window.pywebview.api.key_depth();
          if (!alive) return;
          if (r?.ok) {
            setProblem(null);
            if (r.on) setActs(old => old.keys !== r.keys || old.last?.n !== r.last?.n || old.on.join() !== r.on.join() ? {
              on: r.on,
              last: r.last,
              keys: r.keys
            } : old);
            setDepths(old => old && old.every((v, i) => v === r.depths[i]) ? old : r.depths);
            setMost(old => r.depths.some((v, i) => v > old[i]) ? old.map((v, i) => Math.max(v, r.depths[i])) : old);
          } else {
            setDepths(null);
            setActs(old => ({
              ...old,
              on: []
            }));
            setProblem(problems[r?.kind] ? r.kind : 'link');
            if (r?.kind !== 'stale') wait = 1000;
          }
        } catch {
          if (!alive) return;
          setDepths(null);
          setActs({
            on: [],
            last: null,
            keys: true
          });
          setProblem('stale');
          wait = 1000;
        }
        if (alive) timer = setTimeout(poll, wait);
      };
      poll();
      return () => {
        alive = false;
        clearTimeout(timer);
      };
    }, [api, paused]);
    if (paused) return /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h1", {
      className: "font-title"
    }, tx(['Key depth', 'Глубина нажатия'])), /*#__PURE__*/React.createElement("p", {
      role: "status",
      "data-testid": "depth-state"
    }, tx(['Connect to resume depth readings.', 'Подключите клавиатуру, чтобы возобновить чтение глубины.'])));
    return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("h1", {
      className: "font-title"
    }, tx(['Key depth', 'Глубина нажатия'])), /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)]"
    }, tx(['How deep each key is pressed right now, in millimetres. The small number is the deepest press since reset.', 'Как глубоко нажата каждая клавиша прямо сейчас, в миллиметрах. Мелкое число: самое глубокое нажатие после сброса.']))), !api ? /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("p", null, tx(['Available in the desktop app only.', 'Доступно только в программе для Windows.']))) : /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center justify-between gap-3"
    }, /*#__PURE__*/React.createElement("p", {
      role: "status",
      "data-testid": "depth-state",
      className: 'text-sm' + (problem ? ' text-amber-400' : '')
    }, tx(problem ? problems[problem] : depths ? ['Reading', 'Идёт чтение'] : ['Connecting…', 'Подключаюсь…'])), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: () => setMost(depths ? [...depths] : Array(81).fill(0))
    }, tx(['Reset the deepest', 'Сбросить максимумы']))), acts.keys ? /*#__PURE__*/React.createElement(Boog75LastPress, {
      last: acts.last,
      mark: mark,
      lang: lang,
      name: i => {
        const k = layout.find(k => Number(k.index) === i);
        return k ? window.AetherBoog75Key.name(k) : '#' + i;
      }
    }) : /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-amber-400 mt-3",
      style: pressStyle
    }, tx(['Windows does not report key presses, so only the depth is shown.', 'Windows не сообщает о нажатиях, поэтому видна только глубина.'])), note, /*#__PURE__*/React.createElement("div", {
      className: "mt-4"
    }), /*#__PURE__*/React.createElement(window.AetherBoog75Case, {
      role: "group",
      "aria-label": tx(['Depth of keys', 'Глубина клавиш'])
    }, layout.map(k => {
      const i = Number(k.index),
        v = depths?.[i] ?? 0,
        on = acts.on.includes(i),
        m = mark?.(i);
      return /*#__PURE__*/React.createElement("div", {
        key: i,
        "data-testid": 'depth-' + i,
        "data-on": on ? '1' : '0',
        title: k.name + (on ? tx([' · on', ' · сработала']) : ''),
        className: "a2-key",
        style: {
          ...window.AetherBoog75Key.pos(k),
          ...(on ? {
            outline: '2px solid ' + GREEN,
            outlineOffset: 1
          } : {})
        }
      }, /*#__PURE__*/React.createElement("div", {
        style: {
          position: 'absolute',
          left: 0,
          right: 0,
          top: 0,
          height: `${v / 40 * 100}%`,
          background: on ? GREEN : 'color-mix(in srgb, var(--accent) 45%, #15181a)'
        }
      }), Number.isFinite(m) && /*#__PURE__*/React.createElement("div", {
        "data-testid": 'mark-' + i,
        style: {
          position: 'absolute',
          left: 0,
          right: 0,
          top: `${m / 4 * 100}%`,
          borderTop: '1px solid rgba(255,255,255,.55)'
        }
      }), on && /*#__PURE__*/React.createElement("span", {
        "aria-hidden": "true",
        style: {
          position: 'absolute',
          right: 3,
          top: 3,
          width: 7,
          height: 7,
          borderRadius: 7,
          background: '#fff'
        }
      }), /*#__PURE__*/React.createElement("div", {
        className: "flex flex-col items-center justify-center",
        style: {
          position: 'absolute',
          inset: 0
        }
      }, /*#__PURE__*/React.createElement("span", {
        className: "a2-key-foot"
      }, window.AetherBoog75Key.name(k)), /*#__PURE__*/React.createElement("b", {
        className: "a2-key-name"
      }, depths ? mm(v) : '—'), /*#__PURE__*/React.createElement("span", {
        className: "a2-key-foot"
      }, mm(most[i]))));
    })), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3"
    }, tx(['A green key with a dot has acted and is on. Another colour: it is only moving. The thin line is the set first press point.', 'Зелёная клавиша с точкой сработала и нажата. Другой цвет: клавиша только движется. Тонкая черта: заданная глубина первого нажатия.'])), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx(['The step is about 0.1 mm, up to 13 readings per second. While this screen is open, Aether asks the keyboard for depth. The press itself is reported by the keyboard, so green is its own decision and not a guess from the depth. Fn never reports a press. Nothing is saved or sent anywhere. At a press the depth is read at once, but a quick key has already gone deeper by then: press slowly to see the exact point.', 'Шаг около 0,1 мм, до 13 замеров в секунду. Пока открыт этот экран, Aether спрашивает у клавиатуры глубину. О срабатывании сообщает сама клавиатура, поэтому зелёный цвет это её решение, а не расчёт по глубине. Fn о нажатии не сообщает. Ничего никуда не записывается и не отправляется. При нажатии глубина читается сразу, но быстрая клавиша к этому времени уже ушла глубже: чтобы увидеть точное место, нажимайте медленно.']))));
  }
  window.AetherBoog75Depth = Boog75Depth;
})();