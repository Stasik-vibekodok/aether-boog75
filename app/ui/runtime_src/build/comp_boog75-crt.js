/* Continuous Rapid Trigger for every key (firmware R138), or the ordinary one. Writes through crt_set. */
(() => {
  function Crt({
    lang,
    points,
    selected,
    layout,
    busy,
    connected,
    writeLock,
    call,
    cardClass,
    firstPoint
  }) {
    const tx = (en, ru) => lang === 'ru' ? ru : en,
      crt = points?.crt,
      ready = crt?.state === 'ready',
      off = new Set(crt?.off || []);
    const order = layout.map(k => Number(k.index)),
      name = i => {
        const k = layout.find(k => Number(k.index) === i);
        return k ? window.AetherBoog75Key.name(k) : '#' + i;
      };
    const fit = order.filter(i => selected.has(i) && points?.eligible?.includes(i)),
      on = fit.filter(i => !off.has(i)),
      ordinary = order.filter(i => off.has(i) && points?.eligible?.includes(i));
    const names = list => list.length >= 80 ? tx('all except Fn', 'все, кроме Fn') : list.map(name).join(', '),
      half = ordinary.filter(i => points.values[i] === 35),
      a = points?.fine?.adaptive,
      adaptive = ready && a?.on ? ordinary.filter(i => a.keys.includes(i)) : [];
    const title = tx('Continuous for the selected keys', 'Continuous у выбранных клавиш');
    return /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "data-testid": "crt",
      "data-state": crt?.state || ''
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex items-center justify-between gap-3"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "flex items-center gap-2"
    }, "Continuous Rapid Trigger", /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('About Continuous Rapid Trigger', 'О Continuous Rapid Trigger'),
      text: tx('Rapid Trigger lets a key go as soon as the finger moves up, and presses it again when the finger moves down. The question is where that ends.\n\nContinuous on: it works until the key is fully released, up to the very top.\n\nContinuous off, the ordinary Rapid Trigger: it works only below the first press point. Above it the key is always released, and it acts again only when it passes that point.\n\nThe first press point is the own point of the key, or the Press distance if it has none. With 0.1 mm there is no difference.\n\nThe keyboard keeps the choice only while it has power, Aether sends it again.', 'Rapid Trigger отпускает клавишу, как только палец пошёл вверх, и нажимает снова, когда он пошёл вниз. Вопрос в том, где это заканчивается.\n\nContinuous включён: так работает, пока клавиша не отпущена полностью, до самого верха.\n\nContinuous выключен, это обычный Rapid Trigger: так работает только ниже точки первого нажатия. Выше неё клавиша всегда отпущена, а снова сработает, только пройдя эту точку.\n\nТочка первого нажатия это свой порог клавиши, а если его нет, расстояние Press. При 0,1 мм разницы нет.\n\nКлавиатура помнит выбор, только пока есть питание, Aether отправит его снова.')
    })), /*#__PURE__*/React.createElement(window.AetherBoog75Switch, {
      label: title,
      checked: !ready || fit.length > 0 && on.length === fit.length,
      disabled: !ready || busy || !!writeLock || !fit.length,
      onChange: v => call('crt_set', fit, v)
    })), !ready ? /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2",
      "data-testid": "crt-state"
    }, !connected || !points ? tx('Read the keyboard first.', 'Сначала прочитайте клавиатуру.') : tx('Now it is on for every key and cannot be switched off: that needs firmware R138.', 'Сейчас он включён у всех клавиш и не выключается: для этого нужна прошивка R138.')) : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2",
      "data-testid": "crt-state"
    }, !fit.length ? tx('Choose keys with Rapid Trigger, then switch it for them.', 'Выберите клавиши с Rapid Trigger и переключите его для них.') : /*#__PURE__*/React.createElement(React.Fragment, null, tx('Selected keys now: ', 'Сейчас у выбранных: '), /*#__PURE__*/React.createElement("b", null, on.length === fit.length ? tx('on', 'включён') : on.length ? tx('mixed', 'по-разному') : tx('off', 'выключен')))), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2",
      "data-testid": "crt-list"
    }, ordinary.length ? /*#__PURE__*/React.createElement(React.Fragment, null, tx('Off for keys: ', 'Выключен у клавиш: '), /*#__PURE__*/React.createElement("b", null, names(ordinary))) : tx('On for all keys, as after every start of the keyboard.', 'Включён у всех клавиш, как после каждого включения клавиатуры.')), fit.length > 0 && fit.every(i => firstPoint(i) < .16) && /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-[var(--text-dim)] mt-2",
      "data-testid": "crt-same"
    }, tx('The selected keys act at 0.1 or 0.15 mm, so you will feel no difference.', 'Выбранные клавиши срабатывают на 0,1 или 0,15 мм, поэтому разницы вы не почувствуете.')), half.length > 0 && /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-[var(--text-dim)] mt-2"
    }, tx('With a point of 0.15 mm both kinds do the same: ', 'При пороге 0,15 мм оба вида работают одинаково: '), names(half)), adaptive.length > 0 && /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-amber-400 mt-2",
      "data-testid": "crt-adaptive"
    }, tx('Adaptive Rapid Trigger works only together with Continuous, so it is off for: ', 'Adaptive Rapid Trigger работает только вместе с Continuous, поэтому не действует у клавиш: '), names(adaptive))));
  }
  window.AetherBoog75Crt = Crt;
})();