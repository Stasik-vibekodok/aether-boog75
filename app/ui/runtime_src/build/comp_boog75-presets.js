/* Ready pictures of static colours, as the presets of Wootility. Its demo (wootility.io, 24.12.2026) shows them on an 80HE,
   the colours are read off the screen by eye and laid out for the 81 keys of the BOOG75. A picture becomes painted keys. */
(() => {
  const {
    useMemo
  } = React;
  const unit = k => (Number(k.x) - 10) / 38,
    middle = k => unit(k) + Number(k.width) / 76,
    row = k => Math.round((Number(k.y) - 15) / 42);
  const is = (...codes) => k => codes.includes(k.code),
    like = r => k => r.test(k.code);
  const wasd = is('KeyW', 'KeyA', 'KeyS', 'KeyD'),
    arrows = like(/^Arrow/),
    letters = like(/^Key[A-Z]$/),
    digits = like(/^Digit/),
    top = like(/^(Escape|F\d+|Home)$/),
    space = is('Space');
  const signs = is('BracketLeft', 'BracketRight', 'Semicolon', 'Quote', 'Comma', 'Period', 'Slash'),
    bottom = like(/^(Control|Meta|Alt)|^KeyFn$/),
    nav = is('Delete', 'PageUp', 'PageDown');
  // The first rule that fits gives the colour, `rest` is for all others.
  const rules = (rest, ...list) => k => (list.find(([, fits]) => fits.some(f => f(k))) || [rest])[0];
  // Four blocks from left to right, the borders run between the same keys as there.
  const blocks = (...colours) => k => {
    const at = (space(k) ? middle(k) : unit(k)) + .02;
    return colours[k.code === 'ShiftRight' || at > 12.6 ? 3 : at >= 9 ? 2 : at >= 5 ? 1 : 0];
  };
  const hex = c => '#' + c.map(v => Math.round(v).toString(16).padStart(2, '0')).join('');
  const fade = (stops, at) => {
    let i = stops.findIndex(([p]) => p >= at);
    if (i < 0) i = stops.length - 1;
    if (!i) return stops[0][1];
    const [a, x] = stops[i - 1],
      [b, y] = stops[i],
      t = (Math.min(at, b) - a) / (b - a),
      rgb = s => [1, 3, 5].map(j => parseInt(s.substr(j, 2), 16));
    return hex(rgb(x).map((v, j) => v + (rgb(y)[j] - v) * t));
  };
  const rainbow = '#ff00c8 #8c00ff #0000ff #0080ff #00ffff #00ff80 #00ff00 #80ff00 #e0ff00 #ffc800 #ff8000 #ff4800 #ff0000'.split(' ').map((c, i, all) => [i / (all.length - 1), c]);
  const sunset = [[0, '#ffe600'], [.2, '#ffe600'], [.5, '#ffb52e'], [.68, '#ff8a42'], [.84, '#e0607c'], [1, '#a030d8']];
  const PRESETS = [['rainbow', ['Rainbow', 'Радуга'], k => fade(rainbow, middle(k) / 15.5)], ['seawave', ['Seawave', 'Морская волна'], blocks('#1000ff', '#1c77ff', '#1de8ff', '#21ff90')], ['inferno', ['Inferno', 'Инферно'], blocks('#ff0000', '#ff5200', '#ff7d00', '#ffbe00')], ['miami', ['Miami FPS', 'Майами FPS'], rules('#a80dff', ['#ffe400', [wasd, arrows]], ['#ff0daa', [digits, is('Minus', 'Equal')]], ['#00fff5', [letters, signs, space, is('AltLeft', 'AltRight')]])], ['breeze', ['Summer Breeze', 'Летний бриз'], rules('#00ff94', ['#e4ff1b', [top, wasd, arrows, space]], ['#ffc300', [bottom, is('Backquote', 'Tab', 'CapsLock', 'ShiftLeft', 'Enter')]])], ['alternator', ['Alternator', 'Альтернатор'], rules('#00fff0', ['#fff700', [bottom, space, is('Escape', 'F5', 'F6', 'F7', 'F8', 'F13', 'Home', 'Backspace', 'Tab', 'CapsLock', 'Enter', 'ShiftLeft', 'ShiftRight')]])], ['clay', ['Clay', 'Глина'], rules('#0d59ff', ['#f20dff', [digits, nav, is('Backspace', 'Backslash')]], ['#f20d8c', [letters, arrows]])], ['lekker', ['Lekker', 'Lekker'], rules('#30e4a8', ['#ffc314', [arrows, is('Escape', 'ShiftRight')]], ['#ffffff', [letters, digits, signs, space, like(/^F([1-49]|1[0-2])$/), is('Backquote', 'Minus', 'Equal')]])], ['sunset', ['Sunset', 'Закат'], k => fade(sunset, middle(k) / 15.5 * .85 + row(k) / 5 * .15)]];
  const keysOf = paint => Object.fromEntries(window.AetherBoog75PreviewLayout.map(k => [String(k.index), paint(k)]));
  const same = (a, b) => Object.keys(a).length === Object.keys(b).length && Object.keys(a).every(i => a[i] === b[i]);
  function Presets({
    lang,
    mask,
    disabled,
    onPick
  }) {
    const all = useMemo(() => PRESETS.map(([id, name, paint]) => ({
      id,
      name: name[lang === 'ru' ? 1 : 0],
      keys: keysOf(paint)
    })), [lang]);
    return /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": lang === 'ru' ? 'Готовые раскраски' : 'Presets',
      className: "a2-presets"
    }, all.map(p => {
      const on = !!mask.on && same(mask.keys, p.keys);
      return /*#__PURE__*/React.createElement("button", {
        key: p.id,
        type: "button",
        "data-preset": p.id,
        "aria-pressed": on,
        disabled: disabled,
        className: on ? 'on' : '',
        onClick: () => onPick(on ? {} : p.keys)
      }, /*#__PURE__*/React.createElement("svg", {
        "aria-hidden": "true",
        viewBox: "6 10 614 254"
      }, window.AetherBoog75PreviewLayout.map(k => /*#__PURE__*/React.createElement("rect", {
        key: k.index,
        x: k.x,
        y: k.y,
        width: k.width,
        height: k.height,
        rx: "6",
        fill: p.keys[k.index]
      }))), /*#__PURE__*/React.createElement("span", null, p.name));
    }));
  }
  // The name of the picture that is on the keys, as long as nobody has changed it with the brush.
  let known = null;
  const nameOf = (keys, lang) => {
    known = known || PRESETS.map(([, name, paint]) => [name, keysOf(paint)]);
    return known.find(([, p]) => same(keys, p))?.[0][lang === 'ru' ? 1 : 0];
  };
  Object.assign(window, {
    AetherBoog75Presets: Presets,
    AetherBoog75PresetName: nameOf,
    AetherBoog75PresetKeys: () => Object.fromEntries(PRESETS.map(([id,, paint]) => [id, keysOf(paint)]))
  });
})();