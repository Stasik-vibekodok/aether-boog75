/* Presses that came alone after a long silence (boog75_lonely.py). Only these are remembered: the key and the time. */
(() => {
  const {
    useState,
    useEffect
  } = React;
  function Boog75Lonely({
    lang,
    name,
    buttonClass,
    cardClass
  }) {
    const tx = (en, ru) => lang === 'ru' ? ru : en,
      api = window.pywebview?.api,
      able = typeof api?.lonely_status === 'function';
    const [state, setState] = useState(null),
      [error, setError] = useState('');
    const ask = async (call, ...args) => {
      try {
        const r = await window.pywebview.api[call](...args);
        if (r?.ok) {
          setState(r.lonely);
          setError('');
        } else setError(tx('Aether did not take this. Try again.', 'Aether это не принял. Попробуйте ещё раз.'));
      } catch {
        setError(tx('Aether did not answer. Try again.', 'Aether не ответил. Попробуйте ещё раз.'));
      }
    };
    useEffect(() => {
      if (!able) return;
      ask('lonely_status');
      const id = setInterval(() => {
        if (!document.hidden) ask('lonely_status');
      }, 15000);
      return () => clearInterval(id);
    }, [able]);
    if (!able) return null;
    const time = at => new Date(at).toLocaleString(lang === 'ru' ? 'ru-RU' : 'en-GB', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit'
    });
    return /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "data-testid": "lonely"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-xl mr-auto flex items-center gap-2"
    }, tx('Lonely presses', 'Одинокие нажатия'), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('What is “Lonely presses”?', 'Что такое «Одинокие нажатия»?'),
      text: tx('A false press looks like this: 5 minutes of silence, one short press, and a minute of silence again. Aether keeps its key and time, the last 50.\n\nShift, Ctrl, Alt, Win, Fn, Space and Esc are not counted.\n\nA key that you pressed yourself, for example to wake the screen, gets on the list too. One entry proves nothing, the same key again and again does.', 'Ложное нажатие выглядит так: 5 минут тишины, одно короткое нажатие и снова минута тишины. Aether запоминает его клавишу и время, не больше 50 последних.\n\nКлавиши Shift, Ctrl и Alt, а также Win, Fn, пробел и Esc не считаются.\n\nКлавиша, которую вы нажали сами, например чтобы разбудить экран, тоже попадёт в список. Одна запись ничего не доказывает, а одна и та же клавиша раз за разом уже подозрительна.')
    })), state?.list.length > 0 && /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      onClick: () => ask('lonely_clear')
    }, tx('Clear the list', 'Очистить список')), /*#__PURE__*/React.createElement(window.AetherBoog75Switch, {
      label: tx('Remember lonely presses', 'Запоминать одинокие нажатия'),
      checked: !!state?.on,
      disabled: !state,
      onChange: on => ask('lonely_set', on)
    })), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2"
    }, tx('Looks for false presses: a key acted by itself while nobody was typing. If the list is empty, there were none. Only such a press is remembered, no other is written down.', 'Ловит ложные нажатия: клавиша сработала сама, пока никто не печатал. Если список пуст, их не было. Запоминается только такое нажатие, остальные никуда не записываются.')), error && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "text-sm mt-2 text-amber-400"
    }, error), state && !state.on && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3"
    }, tx('Switched off: new presses are not remembered.', 'Выключено: новые нажатия не запоминаются.')), state?.on && !state.listening && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3 text-amber-400"
    }, tx('Aether does not hear the keys of this keyboard now, so nothing is remembered.', 'Сейчас Aether не слышит клавиш этой клавиатуры, поэтому ничего не запоминает.')), state && (state.list.length ? /*#__PURE__*/React.createElement("ul", {
      className: "text-sm mt-3 max-h-48 overflow-auto space-y-1",
      "data-testid": "lonely-list",
      style: {
        fontVariantNumeric: 'tabular-nums'
      }
    }, state.list.map((x, i) => /*#__PURE__*/React.createElement("li", {
      key: x.at + i
    }, time(x.at), " \xB7 ", /*#__PURE__*/React.createElement("b", null, name(x.key))))) : /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3",
      "data-testid": "lonely-none"
    }, tx('None so far.', 'Пока ни одного.'))));
  }
  window.AetherBoog75Lonely = Boog75Lonely;
})();