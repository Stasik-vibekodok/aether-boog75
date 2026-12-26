/* Areas of the screen with keys of their own, for "Screen colours": health, mana and skills of a game (the owner's wish of 25.12.2026).
   Keys are chosen on the big keyboard, the place on a picture of the screen. The picture stays in the memory of this window. */
(() => {
  const {
    useState,
    useRef,
    useEffect,
    useLayoutEffect
  } = React;
  const MOST = 10,
    WAIT = 5,
    ZOOMS = [1, 2, 4, 8],
    LEAST = .002,
    LENS = 11;
  // One dot of the picture is kept as a tiny box around its middle, smaller than any frame (POINT in boog75_screen.py).
  const HALF = .00051,
    isDot = b => !!b && b[2] - b[0] < .0015 && b[3] - b[1] < .0015;
  const dotOf = (at, size) => Math.min(size - 1, Math.floor(at * size)),
    around = (n, size) => {
      const c = Math.min(1 - HALF, Math.max(HALF, (n + .5) / size));
      return [c - HALF, c + HALF];
    };
  const hues = ['#e5484d', '#3e8bff', '#30a46c', '#f5a524', '#a45cff', '#12b5cb', '#ff6fb1', '#a3d93c', '#b98a5e', '#c9d1d9'];
  const ink = c => {
    const [r, g, b] = [1, 3, 5].map(i => parseInt(c.substr(i, 2), 16));
    return r * .299 + g * .587 + b * .114 > 130 ? '#10151b' : '#fff';
  };
  const empty = {
      on: false,
      rest: true,
      list: []
    },
    fresh = () => ({
      name: '',
      keys: [],
      box: null,
      one: false
    }),
    ready = a => !!a.box && a.keys.length > 0;
  const title = (a, n, lang) => a.name || (lang === 'ru' ? 'Область ' : 'Area ') + (n + 1);
  let lastShot = null;

  // The window answers at once, the keyboard follows. `newest` is there for a change made before the window is drawn again.
  function useAreas(light, send) {
    const [draft, setDraft] = useState(null),
      [at, setAt] = useState(0),
      newest = useRef(null),
      strokes = useRef(0),
      alive = useRef(true);
    useEffect(() => {
      alive.current = true;
      return () => {
        alive.current = false;
      };
    }, []);
    const all = draft || light?.areas || empty,
      current = Math.min(at, Math.max(0, all.list.length - 1)),
      now = () => newest.current || all;
    const put = async next => {
      const id = ++strokes.current;
      newest.current = next;
      setDraft(next);
      await send({
        areas: next
      });
      if (alive.current && id === strokes.current) {
        newest.current = null;
        setDraft(null);
      }
    };
    const listed = () => {
      const list = now().list;
      return list.length ? list : [fresh()];
    };
    const change = what => put({
      ...now(),
      on: true,
      list: listed().map((a, i) => i === current ? {
        ...a,
        ...what
      } : a)
    });
    // A key belongs to one area. Keys that are all in this one already leave it.
    const touch = keys => {
      const list = listed(),
        own = list[current].keys,
        off = keys.every(k => own.includes(k));
      if (!keys.length) return;
      put({
        ...now(),
        on: true,
        list: list.map((a, i) => ({
          ...a,
          keys: i === current && !off ? [...new Set([...a.keys, ...keys])] : a.keys.filter(k => !keys.includes(k))
        }))
      });
    };
    return {
      all,
      current,
      area: all.list[current],
      ready: all.list.filter(ready).length,
      choose: setAt,
      change,
      touch,
      put: what => put({
        ...now(),
        ...what
      }),
      add: () => {
        const list = now().list;
        if (list.length < MOST) {
          setAt(list.length);
          put({
            ...now(),
            on: true,
            list: [...list, fresh()]
          });
        }
      },
      remove: () => {
        setAt(Math.max(0, current - 1));
        put({
          ...now(),
          list: now().list.filter((_, i) => i !== current)
        });
      }
    };
  }
  // What the big keyboard shows while areas are chosen.
  const boardOf = (areas, lang) => ({
    label: lang === 'ru' ? 'Клавиши области' : 'Keys of the area',
    selected: new Set(areas.area?.keys || []),
    onKeys: areas.touch,
    hint: lang === 'ru' ? `Клавиши для «${title(areas.area || fresh(), areas.current, lang)}»: щёлкните клавишу или обведите несколько рамкой` : `Keys for “${title(areas.area || fresh(), areas.current, lang)}”: click a key, or draw a frame around several`,
    view: i => {
      const n = areas.all.list.findIndex(a => a.keys.includes(i));
      return {
        ...(n >= 0 ? {
          colour: hues[n],
          ink: ink(hues[n]),
          badge: String(n + 1)
        } : {}),
        label: (lang === 'ru' ? 'Выбрать ' : 'Choose ') + window.AetherBoog75PreviewLayout.find(k => Number(k.index) === i).name
      };
    }
  });
  function Stage({
    shot,
    dots,
    setDots,
    areas,
    zoom,
    setZoom,
    lang
  }) {
    const lens = useRef(null),
      [over, setOver] = useState(null),
      outer = useRef(null),
      inner = useRef(null),
      keep = useRef(null),
      [drag, setDrag] = useState(null),
      box = areas.area?.box;
    // The chosen area stays in the middle when the picture grows, or what was in the middle before.
    const turn = (z, spot) => {
      const v = outer.current;
      keep.current = spot || (box ? [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2, .5, .5] : [(v.scrollLeft + v.clientWidth / 2) / v.scrollWidth, (v.scrollTop + v.clientHeight / 2) / v.scrollHeight, .5, .5]);
      setZoom(z);
    };
    useLayoutEffect(() => {
      const v = outer.current,
        k = keep.current;
      if (!k) return;
      keep.current = null;
      v.scrollLeft = k[0] * v.scrollWidth - k[2] * v.clientWidth;
      v.scrollTop = k[1] * v.scrollHeight - k[3] * v.clientHeight;
    }, [zoom]);
    const place = e => {
      const r = inner.current.getBoundingClientRect(),
        c = v => Math.min(1, Math.max(0, v));
      return [c((e.clientX - r.left) / r.width), c((e.clientY - r.top) / r.height)];
    };
    // A magnifier beside the mouse: at its usual size the picture shows a dot smaller than one of the window.
    const look = e => {
      if (!shot || !dots) return;
      const p = place(e),
        r = outer.current.getBoundingClientRect(),
        side = (v, whole) => Math.max(4, v + 136 > whole ? v - 134 : v + 22);
      setOver({
        left: side(e.clientX - r.left, r.width),
        top: side(e.clientY - r.top, r.height),
        at: [dotOf(p[0], shot.width), dotOf(p[1], shot.height)]
      });
    };
    useLayoutEffect(() => {
      if (!over || !lens.current || !dots) return;
      const c = lens.current.getContext('2d'),
        n = (LENS - 1) / 2;
      c.imageSmoothingEnabled = false;
      c.clearRect(0, 0, 110, 110);
      c.drawImage(dots.canvas, over.at[0] - n, over.at[1] - n, LENS, LENS, 0, 0, 110, 110);
    }, [over, dots]);
    const loaded = e => {
      const canvas = document.createElement('canvas');
      canvas.width = shot.width;
      canvas.height = shot.height;
      const c = canvas.getContext('2d', {
        willReadFrequently: true
      });
      c.drawImage(e.target, 0, 0, shot.width, shot.height);
      setDots(c);
    };
    // Ctrl and the wheel, as in a map. Without Ctrl the page or the enlarged picture scrolls.
    useEffect(() => {
      const v = outer.current,
        wheel = e => {
          if (!e.ctrlKey) return;
          e.preventDefault();
          const z = ZOOMS[ZOOMS.indexOf(zoom) + (e.deltaY < 0 ? 1 : -1)];
          if (!z || !shot) return;
          const r = v.getBoundingClientRect(),
            p = place(e);
          turn(z, [...p, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]);
        };
      v.addEventListener('wheel', wheel, {
        passive: false
      });
      return () => v.removeEventListener('wheel', wheel);
    });
    const down = e => {
      if (e.button !== 0 || !shot) return;
      e.preventDefault();
      const tag = e.target.closest?.('.a2-spot b')?.parentNode.dataset.box,
        from = place(e),
        x = e.clientX,
        y = e.clientY;
      let to = from,
        moved = false;
      const move = m => {
        if (!moved && Math.hypot(m.clientX - x, m.clientY - y) < 5) return;
        moved = true;
        to = place(m);
        setDrag([from, to]);
      };
      const end = () => {
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerup', up);
        window.removeEventListener('pointercancel', end);
        setDrag(null);
      };
      const up = () => {
        end();
        if (moved) {
          const side = i => {
              const a = Math.min(from[i], to[i]),
                b = Math.max(from[i], to[i]),
                low = Math.min(a, 1 - LEAST);
              return [low, Math.max(b, low + LEAST)];
            },
            [l, r] = side(0),
            [t, b] = side(1);
          areas.change({
            box: [l, t, Math.min(1, r), Math.min(1, b)]
          });
          return;
        }
        // A click on the number of another area chooses that area, anywhere else it takes the dot under the mouse.
        if (tag) {
          areas.choose(Number(tag) - 1);
          return;
        }
        const [l, r] = around(dotOf(from[0], shot.width), shot.width),
          [t, b] = around(dotOf(from[1], shot.height), shot.height);
        areas.change({
          box: [l, t, r, b]
        });
      };
      window.addEventListener('pointermove', move);
      window.addEventListener('pointerup', up);
      window.addEventListener('pointercancel', end);
    };
    const frame = (b, n, on, key) => /*#__PURE__*/React.createElement("div", {
      key: key,
      "data-box": n + 1,
      className: 'a2-spot' + (on ? ' on' : '') + (key !== 'drag' && isDot(b) ? ' dot' : '') + (b[1] * zoom < .08 ? ' low' : '') + ((1 - b[0]) * zoom < .05 ? ' end' : ''),
      style: {
        ...(key !== 'drag' && isDot(b) ? {
          left: `${(b[0] + b[2]) * 50}%`,
          top: `${(b[1] + b[3]) * 50}%`,
          width: 0,
          height: 0
        } : {
          left: `${b[0] * 100}%`,
          top: `${b[1] * 100}%`,
          width: `${(b[2] - b[0]) * 100}%`,
          height: `${(b[3] - b[1]) * 100}%`
        }),
        '--hue': hues[n]
      }
    }, /*#__PURE__*/React.createElement("b", {
      style: {
        color: ink(hues[n])
      }
    }, n + 1));
    return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "relative"
    }, /*#__PURE__*/React.createElement("div", {
      ref: outer,
      "data-testid": "area-stage",
      className: "a2-stage",
      onScroll: () => setOver(null),
      style: {
        aspectRatio: shot ? `${shot.width}/${shot.height}` : '16/9'
      }
    }, /*#__PURE__*/React.createElement("div", {
      ref: inner,
      className: 'a2-stage-in' + (shot ? ' ready' : ''),
      style: {
        width: `${zoom * 100}%`,
        height: `${zoom * 100}%`
      },
      onPointerDown: down,
      onPointerMove: look,
      onPointerLeave: () => setOver(null)
    }, shot ? /*#__PURE__*/React.createElement("img", {
      alt: "",
      draggable: false,
      src: shot.picture,
      onLoad: loaded,
      style: zoom >= 4 ? {
        imageRendering: 'pixelated'
      } : undefined
    }) : /*#__PURE__*/React.createElement("p", null, lang === 'ru' ? `Здесь будет картинка экрана. Нажмите «Снимок экрана», перейдите в игру и подождите ${WAIT} секунд.` : `The picture of your screen comes here. Press “Take a picture”, switch to your game and wait ${WAIT} seconds.`), areas.all.list.map((a, n) => a.box && !(drag && n === areas.current) && frame(a.box, n, n === areas.current, n)), drag && frame([Math.min(drag[0][0], drag[1][0]), Math.min(drag[0][1], drag[1][1]), Math.max(drag[0][0], drag[1][0]), Math.max(drag[0][1], drag[1][1])], areas.current, true, 'drag'))), over && dots && /*#__PURE__*/React.createElement("div", {
      className: "a2-lens",
      "data-testid": "area-lens",
      "aria-hidden": "true",
      style: {
        left: over.left,
        top: over.top
      }
    }, /*#__PURE__*/React.createElement("canvas", {
      ref: lens,
      width: 110,
      height: 110
    }), /*#__PURE__*/React.createElement("i", null))), shot && /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2 mt-2 text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "mr-auto text-xs opacity-75"
    }, lang === 'ru' ? 'Щёлкните один пиксель или обведите место рамкой. Ctrl и колесо мыши увеличивают картинку.' : 'Click one pixel, or draw a frame around a place. Ctrl and the mouse wheel enlarge the picture.'), [[-1, '−', lang === 'ru' ? 'Мельче' : 'Smaller'], [1, '+', lang === 'ru' ? 'Крупнее' : 'Larger']].map(([d, sign, name], i) => /*#__PURE__*/React.createElement(React.Fragment, {
      key: d
    }, i === 1 && /*#__PURE__*/React.createElement("span", {
      "data-testid": "area-zoom",
      className: "font-mono w-8 text-center"
    }, zoom, "\xD7"), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-btn",
      "aria-label": name,
      title: name,
      disabled: !ZOOMS[ZOOMS.indexOf(zoom) + d],
      onClick: () => turn(ZOOMS[ZOOMS.indexOf(zoom) + d])
    }, sign)))));
  }
  function Editor({
    areas,
    lang,
    buttonClass,
    cardClass,
    painted,
    onDone
  }) {
    const tx = p => p[lang === 'ru' ? 1 : 0],
      {
        all,
        area,
        current
      } = areas,
      [shot, setShot] = useState(lastShot),
      [left, setLeft] = useState(0),
      [failed, setFailed] = useState(false),
      [zoom, setZoom] = useState(1),
      [typed, setTyped] = useState(null),
      [dots, setDots] = useState(null);
    const alive = useRef(true),
      timer = useRef(0),
      mark = on => buttonClass + (on ? ' ring-2 ring-[var(--accent)]' : '');
    useEffect(() => {
      alive.current = true;
      return () => {
        alive.current = false;
        clearTimeout(timer.current);
      };
    }, []);
    useEffect(() => setTyped(null), [current, area?.name]);
    const take = async () => {
      setLeft(WAIT);
      setFailed(false);
      const clock = setInterval(() => setLeft(v => Math.max(1, v - 1)), 1000);
      let r = null;
      try {
        r = await window.pywebview.api.light_screen(WAIT);
      } catch (e) {}
      clearInterval(clock);
      if (r?.ok) lastShot = r;
      if (!alive.current) return;
      setLeft(0);
      if (r?.ok) {
        setShot(r);
        setZoom(1);
      } else setFailed(true);
    };
    const named = v => {
        clearTimeout(timer.current);
        if (area && v.trim() !== area.name) areas.change({
          name: v.trim()
        });
      },
      name = v => {
        setTyped(v);
        clearTimeout(timer.current);
        timer.current = setTimeout(() => named(v), 350);
      };
    const one = isDot(area?.box),
      seen = one && shot && dots ? `rgb(${[...dots.getImageData(dotOf((area.box[0] + area.box[2]) / 2, shot.width), dotOf((area.box[1] + area.box[3]) / 2, shot.height), 1, 1).data].slice(0, 3).join(',')})` : null;
    const covered = area ? area.keys.filter(k => painted.includes(k)).length : 0;
    return /*#__PURE__*/React.createElement("section", {
      className: cardClass + ' a2-fx-wide',
      "aria-label": tx(['Screen areas', 'Области экрана'])
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3"
    }, /*#__PURE__*/React.createElement("h2", null, tx(['Screen areas', 'Области экрана'])), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx(['What is “Screen areas”?', 'Что такое «Области экрана»?']),
      text: tx(what)
    }), /*#__PURE__*/React.createElement("span", {
      className: "ml-auto text-sm"
    }, tx(['Use them', 'Включены'])), /*#__PURE__*/React.createElement(window.AetherBoog75Switch, {
      label: tx(['Use screen areas', 'Использовать области экрана']),
      checked: all.on,
      disabled: !all.list.length,
      onChange: on => areas.put({
        on
      })
    }), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass + ' go',
      onClick: onDone
    }, tx(['Done', 'Готово']))), /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": tx(['Areas', 'Области']),
      className: "flex flex-wrap gap-2 mt-3"
    }, all.list.map((a, n) => /*#__PURE__*/React.createElement("button", {
      key: n,
      type: "button",
      "data-area": n + 1,
      "aria-pressed": n === current,
      className: 'a2-area' + (n === current ? ' on' : ''),
      onClick: () => areas.choose(n)
    }, /*#__PURE__*/React.createElement("i", {
      style: {
        background: hues[n],
        color: ink(hues[n])
      }
    }, n + 1), title(a, n, lang))), all.list.length < MOST && /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      onClick: areas.add
    }, tx(['+ Add an area', '+ Добавить область']))), area && /*#__PURE__*/React.createElement("div", {
      className: "a2-fx-note mt-3"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2"
    }, /*#__PURE__*/React.createElement("label", {
      className: "flex items-center gap-2"
    }, tx(['Name', 'Название']), /*#__PURE__*/React.createElement("input", {
      type: "text",
      maxLength: 16,
      className: "p-2 w-36",
      placeholder: tx(['Health', 'Здоровье']),
      value: typed ?? area.name,
      onChange: e => name(e.target.value),
      onBlur: () => typed !== null && named(typed)
    })), !one && /*#__PURE__*/React.createElement("span", {
      role: "group",
      "aria-label": tx(['How the keys show it', 'Как клавиши его показывают']),
      className: "flex flex-wrap gap-2"
    }, [[false, ['Stretched over the keys', 'Растянуть по клавишам']], [true, ['One colour', 'Одним цветом']]].map(([v, n]) => /*#__PURE__*/React.createElement("button", {
      key: String(v),
      type: "button",
      "aria-pressed": area.one === v,
      className: mark(area.one === v),
      onClick: () => areas.change({
        one: v
      })
    }, tx(n)))), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-fx-reset ml-auto",
      onClick: areas.remove
    }, tx(['Remove the area', 'Убрать область']))), /*#__PURE__*/React.createElement("p", {
      "data-testid": "area-state",
      className: 'mt-2' + (ready(area) ? '' : ' text-amber-400')
    }, one && /*#__PURE__*/React.createElement(React.Fragment, null, seen && /*#__PURE__*/React.createElement("i", {
      "data-testid": "area-colour",
      style: {
        display: 'inline-block',
        width: 14,
        height: 14,
        borderRadius: 4,
        margin: '0 7px -2px 0',
        background: seen,
        boxShadow: '0 0 0 1px var(--line)'
      }
    }), tx(['One pixel. ', 'Один пиксель. '])), ready(area) ? tx([`Ready. Keys: ${area.keys.length}.`, `Готово. Клавиш: ${area.keys.length}.`]) : !area.keys.length ? tx(['Now choose its keys on the keyboard above.', 'Теперь выберите её клавиши на клавиатуре выше.']) : tx(['Now click a pixel on the picture, or draw a frame around the place.', 'Теперь щёлкните пиксель на картинке или обведите место рамкой.'])), covered > 0 && /*#__PURE__*/React.createElement("p", {
      className: "mt-1 text-amber-400"
    }, tx([`“Painted by hand” covers ${covered} of these keys.`, `«Раскраска вручную» закрывает из них клавиш: ${covered}.`]))), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3 mt-3 mb-2 text-sm"
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: left > 0,
      onClick: take
    }, left > 0 ? tx([`Switch to your game: ${left}`, `Перейдите в игру: ${left}`]) : shot ? tx(['Take a new picture', 'Новый снимок экрана']) : tx(['Take a picture', 'Снимок экрана'])), /*#__PURE__*/React.createElement("span", {
      className: "text-xs opacity-75"
    }, tx([`Taken ${WAIT} seconds after the click, so there is time to switch to the game.`, `Делается через ${WAIT} секунд после щелчка, чтобы вы успели перейти в игру.`]))), failed && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "text-sm text-amber-400 mb-2"
    }, tx(['Windows did not give the picture. Try again. If the game runs in full screen, choose “borderless window” in its settings.', 'Windows не отдала картинку. Попробуйте ещё раз. Если игра идёт в полноэкранном режиме, выберите в её настройках «окно без рамки».'])), /*#__PURE__*/React.createElement(Stage, {
      shot: shot,
      dots: dots,
      setDots: setDots,
      areas: areas,
      zoom: zoom,
      setZoom: setZoom,
      lang: lang
    }), /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": tx(['Keys without an area', 'Клавиши без области']),
      className: "flex flex-wrap items-center gap-2 mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("span", null, tx(['Keys without an area', 'Клавиши без области'])), [[true, ['Colours of the screen', 'Цвета экрана']], [false, ['Dark', 'Не светятся']]].map(([v, n]) => /*#__PURE__*/React.createElement("button", {
      key: String(v),
      type: "button",
      "aria-pressed": all.rest === v,
      className: mark(all.rest === v),
      onClick: () => areas.put({
        rest: v
      })
    }, tx(n)))));
  }
  const what = ['An area is a place of the screen with keys of its own: health, mana, a skill. There can be ten.\n\n1. Choose its keys on the keyboard above.\n2. Take a picture of your game. Click one pixel, and the keys show its colour. Or draw a frame around the place.\n\nA framed place is stretched over its keys. Put a health bar on F1 to F12, and the light gets shorter together with the bar. “One colour” gives all its keys the mean colour of the place.\n\nThe picture stays in the memory of this window until Aether is closed. It is not saved and not sent anywhere.', 'Область это место экрана, у которого свои клавиши: здоровье, мана, умение. Их может быть десять.\n\n1. Выберите её клавиши на клавиатуре выше.\n2. Сделайте снимок игры. Щёлкните один пиксель, и клавиши покажут его цвет. Или обведите место рамкой.\n\nОбведённое место растягивается по своим клавишам. Отдайте полосе здоровья клавиши от F1 до F12, и свет будет укорачиваться вместе с полосой. «Одним цветом»: все её клавиши показывают средний цвет места.\n\nСнимок лежит в памяти этого окна, пока Aether не закрыт. Он не сохраняется и никуда не отправляется.'];
  Object.assign(window, {
    AetherBoog75UseAreas: useAreas,
    AetherBoog75AreaBoard: boardOf,
    AetherBoog75Areas: Editor,
    AetherBoog75AreasHelp: what
  });
})();