/* Settings of firmware R134 (made in R132): 0.15 mm, Adaptive Rapid Trigger, dead zone at the bottom. Writes through fine_set and points_set. */
(() => {
  const {
    useState,
    useEffect
  } = React;
  const text = v => v === 35 ? '0.15' : (v / 10).toFixed(1);
  const NONE = {
    adaptive: {
      on: false,
      keys: [],
      zones: [10, 30],
      distances: [[5, 5], [3, 3], [1, 1]]
    },
    bottom: {
      on: false,
      keys: [],
      depth: 3
    }
  };
  function Fine({
    lang,
    points,
    selected,
    layout,
    busy,
    connected,
    writeLock,
    call,
    buttonClass,
    cardClass
  }) {
    const tx = (en, ru) => lang === 'ru' ? ru : en,
      say = v => tx(text(v), text(v).replace('.', ','));
    const saved = points?.fine || NONE,
      ready = points?.fine?.state === 'ready';
    const [draft, setDraft] = useState(saved);
    useEffect(() => setDraft(points?.fine || NONE), [points]);
    const order = layout.map(k => Number(k.index)),
      name = i => {
        const k = layout.find(k => Number(k.index) === i);
        return k ? window.AetherBoog75Key.name(k) : '#' + i;
      };
    const fit = order.filter(i => selected.has(i) && points?.eligible?.includes(i)),
      space = layout.find(k => k.code === 'Space' || k.name === 'Space'),
      bar = space ? Number(space.index) : 75;
    const off = !ready || busy || !!writeLock,
      part = (which, patch) => setDraft(d => ({
        ...d,
        [which]: {
          ...d[which],
          ...patch
        }
      }));
    const plain = f => JSON.stringify([f.adaptive, f.bottom]),
      changed = plain(draft) !== plain(saved);
    const a = draft.adaptive,
      b = draft.bottom,
      good = v => Number.isInteger(v) && v >= 1 && v <= 40;
    const fine = a.zones.every(good) && a.zones[0] < a.zones[1] && a.distances.flat().every(good);
    const number = (label, value, set, max = 4) => /*#__PURE__*/React.createElement("input", {
      "aria-label": label,
      className: "a2-num font-mono",
      type: "number",
      min: "0.1",
      max: max,
      step: "0.1",
      defaultValue: (value / 10).toFixed(1),
      key: label + value,
      disabled: off,
      onBlur: e => {
        const v = Math.round(Number(e.target.value) * 10);
        if (v >= 1 && v <= max * 10) set(v);else e.target.value = (value / 10).toFixed(1);
      },
      onKeyDown: e => {
        if (e.key === 'Enter') e.currentTarget.blur();
      }
    });
    const keysOf = (which, title) => {
      const keys = draft[which].keys;
      return /*#__PURE__*/React.createElement("div", {
        className: "mt-3"
      }, /*#__PURE__*/React.createElement("p", {
        className: "text-sm",
        "data-testid": which + '-keys'
      }, tx('Keys: ', 'Клавиши: '), keys.length ? keys.length >= 80 ? tx('all except Fn', 'все, кроме Fn') : order.filter(i => keys.includes(i)).map(name).join(', ') : tx('none yet', 'пока нет')), /*#__PURE__*/React.createElement("div", {
        className: "flex flex-wrap gap-2 mt-2"
      }, /*#__PURE__*/React.createElement("button", {
        className: buttonClass,
        disabled: off || !fit.length,
        onClick: () => part(which, {
          keys: [...new Set([...keys, ...fit])].sort((x, y) => x - y),
          on: true
        })
      }, tx('Add selected', 'Добавить выбранные'), " \xB7 ", fit.length), /*#__PURE__*/React.createElement("button", {
        className: buttonClass,
        disabled: off || !keys.some(i => selected.has(i)),
        onClick: () => part(which, {
          keys: keys.filter(i => !selected.has(i))
        })
      }, tx('Remove selected', 'Убрать выбранные'))));
    };
    const heading = (title, which, help, mark) => /*#__PURE__*/React.createElement("div", {
      className: "flex items-center justify-between gap-3"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "flex items-center gap-2"
    }, title, /*#__PURE__*/React.createElement("span", {
      className: "font-mono text-sm px-2 rounded",
      style: {
        background: 'var(--a2-raised)'
      },
      title: tx('This letter marks the keys above', 'Этой буквой отмечены клавиши наверху')
    }, mark), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('Explanation: ', 'Пояснение: ') + title,
      text: help
    })), /*#__PURE__*/React.createElement(window.AetherBoog75Switch, {
      label: title,
      checked: draft[which].on,
      disabled: off,
      onChange: on => part(which, {
        on
      })
    }));
    const now = points?.values?.[bar];
    const [z1, z2] = a.zones,
      mm = tx('mm', 'мм');
    const zoneNames = [`0–${say(z1)} ${mm}`, `${say(z1)}–${say(z2)} ${mm}`, `${say(z2)}–${say(40)} ${mm}`];
    const setPair = (row, col, v) => part('adaptive', {
      distances: a.distances.map((r, n) => n === row ? r.map((x, m) => m === col ? v : x) : r)
    });
    return /*#__PURE__*/React.createElement(React.Fragment, null, !ready && /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      role: "status",
      "data-testid": "fine-state"
    }, /*#__PURE__*/React.createElement("h2", null, !connected || !points ? tx('Read the keyboard first', 'Сначала прочитайте клавиатуру') : tx('Firmware R134 or newer is needed', 'Нужна прошивка R134 или новее')), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, !connected || !points ? tx('Then the program will see whether the firmware knows these settings.', 'Тогда программа узнает, умеет ли прошивка эти настройки.') : tx('The keyboard did not confirm these settings, so nothing on this screen can be written. If it already has R134 or newer, press “Connect / Read”: the reply may have been lost. The program does not install firmware.', 'Клавиатура не подтвердила эти настройки, поэтому записать что-либо с этого экрана нельзя. Если на ней уже стоит R134 или новее, нажмите «Подключить / считать»: ответ мог потеряться. Программа прошивку не ставит.'))), /*#__PURE__*/React.createElement("div", {
      className: 'a2-cards two' + (ready ? '' : ' a2-off')
    }, /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "data-testid": "fine-space"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "flex items-center gap-2"
    }, tx('Space bar at 0.15 mm', 'Пробел на 0,15 мм'), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('About 0.15 mm', 'О значении 0,15 мм'),
      text: tx('A first press between 0.1 and 0.2 mm. On the model 0.1 acts at 0.115 mm, 0.15 at 0.155 and 0.2 at 0.185 mm. Measured noise moves it by about 0.02 mm.\n\nIt changes only the first press of a fully released key.', 'Первое нажатие между 0,1 и 0,2 мм. На модели 0,1 срабатывает на 0,115 мм, 0,15 на 0,155 мм, 0,2 на 0,185 мм. Шум датчика сдвигает это примерно на 0,02 мм.\n\nМеняется только первое нажатие полностью отпущенной клавиши.')
    })), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2"
    }, tx('First press of the space bar now: ', 'Первое нажатие пробела сейчас: '), /*#__PURE__*/React.createElement("b", {
      className: "font-mono",
      "data-testid": "space-now"
    }, !points || points.state !== 'ready' ? '—' : now ? say(now) + ' ' + mm : tx('follows Press', 'по расстоянию Press'))), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-2 mt-3"
    }, [1, 35, 2].map(v => /*#__PURE__*/React.createElement("button", {
      key: v,
      "aria-pressed": now === v,
      className: buttonClass + (now === v ? ' ring-2 ring-[var(--accent)]' : ''),
      disabled: off,
      onClick: () => call('points_set', [bar], v)
    }, say(v), " ", mm)), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: off || !now,
      onClick: () => call('points_set', [bar], 0)
    }, tx('Remove own point', 'Убрать свой порог'))), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-3',
      disabled: off || !fit.length,
      onClick: () => call('points_set', fit, 35)
    }, tx('0.15 mm for selected keys', '0,15 мм выбранным клавишам'), " \xB7 ", fit.length)), /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "data-testid": "fine-bottom"
    }, heading(tx('Dead zone at the bottom', 'Мёртвая зона у дна'), 'bottom', tx('While a key is held near the bottom, small movements do not release it.\n\nThe price is a later release. Measured on the model with a zone of 0.3 mm: 0 to 1.4 ms at a quick release, about 4 ms at a slow one. With 1.0 mm it is up to 14 ms.', 'Пока клавиша удерживается у дна, мелкие движения её не отпускают.\n\nПлата за это: отпускание чуть позже. На модели при зоне 0,3 мм это от 0 до 1,4 мс при быстром отпускании и около 4 мс при медленном. При зоне 1,0 мм до 14 мс.'), tx('D', 'Д')), /*#__PURE__*/React.createElement("label", {
      className: "flex items-center gap-3 mt-3 text-sm"
    }, tx('Height above the bottom', 'Высота над дном'), /*#__PURE__*/React.createElement("input", {
      className: "flex-1 min-w-0",
      type: "range",
      min: "0.1",
      max: "2",
      step: "0.1",
      value: b.depth / 10,
      disabled: off,
      "aria-label": tx('Height above the bottom', 'Высота над дном'),
      onChange: e => part('bottom', {
        depth: Math.round(Number(e.target.value) * 10)
      })
    }), /*#__PURE__*/React.createElement("b", {
      className: "font-mono"
    }, say(b.depth), " ", mm)), keysOf('bottom'))), /*#__PURE__*/React.createElement("section", {
      className: cardClass + (ready ? '' : ' a2-off'),
      "data-testid": "fine-adaptive"
    }, heading('Adaptive Rapid Trigger', 'adaptive', tx('Three zones of depth with their own Press and Release. The zone is chosen by the depth where the key turned, so the distance does not change while the finger moves.\n\nThe zones are common for all keys in the list. The other keys keep their usual Rapid Trigger. The own first press point stays as it is.', 'Три зоны глубины со своими Press и Release. Зону определяет глубина, на которой клавиша развернулась, поэтому расстояние не меняется посреди движения.\n\nЗоны общие для всех клавиш из списка. У остальных работает обычный Rapid Trigger. Свой порог первого нажатия остаётся прежним.'), 'A'), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3 mt-3 text-sm"
    }, tx('Borders of the zones', 'Границы зон'), " ", number(tx('First border', 'Первая граница'), z1, v => part('adaptive', {
      zones: [v, Math.max(v + 1, z2) > 40 ? 40 : Math.max(v + 1, z2)]
    }), 3.9), " ", number(tx('Second border', 'Вторая граница'), z2, v => part('adaptive', {
      zones: [Math.min(z1, v - 1) || 1, Math.max(v, 2)]
    })), " ", mm), /*#__PURE__*/React.createElement("div", {
      className: "a2-cards mt-3",
      style: {
        gridTemplateColumns: 'repeat(3,minmax(0,1fr))'
      }
    }, a.distances.map((r, n) => /*#__PURE__*/React.createElement("div", {
      key: n,
      className: "rounded-lg p-3",
      style: {
        background: 'var(--a2-raised)'
      }
    }, /*#__PURE__*/React.createElement("b", null, [tx('Top', 'Верх'), tx('Middle', 'Середина'), tx('Bottom', 'Низ')][n]), " ", /*#__PURE__*/React.createElement("span", {
      className: "font-mono text-sm text-[var(--text-dim)]"
    }, zoneNames[n]), ['Press', 'Release'].map((p, m) => /*#__PURE__*/React.createElement("div", {
      key: p,
      className: "flex items-center justify-between gap-2 mt-2 text-sm"
    }, p, /*#__PURE__*/React.createElement("span", null, number(`${p} ${n + 1}`, r[m], v => setPair(n, m, v)), " ", mm)))))), keysOf('adaptive')), ready && changed && /*#__PURE__*/React.createElement("div", {
      className: "a2-apply flex flex-wrap items-center gap-3",
      "data-testid": "fine-apply"
    }, /*#__PURE__*/React.createElement("span", {
      className: "flex-1 text-sm"
    }, fine ? tx('The changes are not in the keyboard yet. Its own memory keeps them only while it has power, the program sends them again.', 'Изменения ещё не в клавиатуре. Она помнит их, только пока есть питание, программа отправит их снова.') : tx('Check the borders and distances.', 'Проверьте границы и расстояния.')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => setDraft(saved)
    }, tx('Discard', 'Сбросить')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: off || !fine,
      onClick: () => call('fine_set', {
        adaptive: draft.adaptive,
        bottom: draft.bottom
      })
    }, tx('Write to the keyboard', 'Записать в клавиатуру'))));
  }
  Object.assign(window, {
    AetherBoog75Fine: Fine,
    AetherBoog75Point: text
  });
})();