/* Firmware updates. Aether steps aside before one and shows afterwards what it has changed. It never starts or installs one. */
(() => {
  const {
    useState,
    useEffect
  } = React;
  const say = lang => (en, ru) => lang === 'ru' ? ru : en;
  const nameOf = (n, tx) => n === 'unknown' ? tx('Unknown', 'Не определена') : n === 'other' ? tx('another one, or I do not know', 'другая или не знаю') : n;
  const when = (at, lang) => at ? new Date(at).toLocaleString(lang === 'ru' ? 'ru-RU' : 'en-GB', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  }) : '';
  const warn = {
    color: '#ff8d84'
  };

  // What the known list of docs/SAFETY.md says about the chosen file.
  function verdict(file, now, tx) {
    const n = file.name,
      here = n && n === now ? tx(' As far as Aether knows, it is on the keyboard already.', ' По записи Aether она уже стоит в клавиатуре.') : '';
    if (file.verdict === 'new' && n === 'R139') return [1, tx('R139 is the recommended firmware. The file matches the reference. Recovery is not guaranteed.', 'R139 — рекомендуемая прошивка. Файл совпадает с эталоном. Восстановление не гарантировано.') + here];
    if (file.verdict === 'new' && n === 'R140') return [1, tx('R140 is experimental. The file matches the reference. The developer recommends R139 instead. Recovery is not guaranteed.', 'R140 — экспериментальная прошивка. Файл совпадает с эталоном. Разработчик рекомендует использовать R139. Восстановление не гарантировано.') + here];
    return {
      new: [1, tx(`${n}: a known file. Experimental firmware, tested on a model. Recovery is not guaranteed.`, `${n}: файл известный. Экспериментальная прошивка проверена на модели. Восстановление не гарантировано.`) + here],
      good: [0, tx(`${n}: a known file, this firmware has worked on your keyboard.`, `${n}: файл известный, эта прошивка работала на вашей клавиатуре.`) + here],
      old: [1, tx(`${n}: a known file. This firmware was on your keyboard earlier, newer ones have fixes that it lacks.`, `${n}: файл известный. Эта прошивка стояла на вашей клавиатуре раньше, в новых есть исправления, которых у неё нет.`) + here],
      odd: [1, tx(`${n}: a known file, but this firmware was never in ordinary use on your keyboard. There is no reason to install it.`, `${n}: файл известный, но для обычной работы эта прошивка на вашей клавиатуре не стояла. Ставить её незачем.`)],
      '2mm': [2, tx(`Do not install ${n}. R130, R131 and R132 have a fault: the keys act only at a depth of about 2 mm.`, `Не ставить ${n}. У прошивок R130, R131 и R132 ошибка: клавиши срабатывают только на глубине около 2 мм.`)],
      nolight: [2, tx(`Do not install ${n}. The effects of Aether do not work with it, R128 took its place.`, `Не ставить ${n}. С ней не работают эффекты Aether, её заменила R128.`)],
      replaced: [2, tx(`Do not install ${n}. R125 took its place.`, `Не ставить ${n}. Её заменила R125.`)],
      unknown: [2, tx('This file is not in the list of known firmware. It may be damaged or meant for another keyboard. Install it only if you know for sure what it is.', 'Этого файла нет в списке известных прошивок. Он может быть повреждён или сделан для другой клавиатуры. Ставьте его, только если точно знаете, что это.')],
      nohex: [2, tx('This is no HEX file of a firmware.', 'Это не файл прошивки HEX.')]
    }[file.verdict];
  }

  // On every screen while the keyboard is let go or its boot loader is connected.
  function Boog75UpdateBanner({
    lang,
    update,
    busy,
    onRelease
  }) {
    const tx = say(lang);
    if (!update?.state) return null;
    const running = update.state === 'update',
      minutes = Math.floor(update.seconds / 60);
    return /*#__PURE__*/React.createElement("section", {
      role: "status",
      className: "a2-card",
      "data-testid": "update-banner",
      "data-state": update.state,
      style: {
        borderColor: 'var(--accent)'
      }
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex-1 min-w-[260px]"
    }, /*#__PURE__*/React.createElement("h2", null, running ? tx('A firmware update is running', 'Идёт обновление прошивки') : tx('The keyboard is let go for a firmware update', 'Клавиатура отпущена для прошивки')), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, running ? update.loader ? tx('The boot loader of the keyboard is connected. Aether waits and touches nothing. Do not pull the cable.', 'Подключён загрузчик клавиатуры. Aether ждёт и ничего не трогает. Не вынимайте кабель.') : tx('The boot loader is gone. Aether waits for the keyboard to come back.', 'Загрузчик отключился. Aether ждёт, когда вернётся клавиатура.') : tx('Aether has stopped the light and closed USB. Now start the firmware program yourself. If you have changed your mind, press the button.', 'Aether остановил свет и закрыл USB. Теперь запустите программу прошивки сами. Если передумали, нажмите кнопку.'), minutes > 0 && ` ${tx('Minutes so far:', 'Прошло минут:')} ${minutes}.`), update.stuck && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "text-sm mt-1 text-amber-400",
      "data-testid": "update-stuck"
    }, tx('This takes longer than usual. Look at the firmware program: if it shows an error, start it again with the same file. The keyboard does not work until the update ends.', 'Это дольше обычного. Посмотрите в программу прошивки: если там ошибка, запустите её ещё раз с тем же файлом. Пока обновление не закончено, клавиатура не работает.'))), update.held && !update.loader && /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-btn",
      disabled: busy,
      onClick: onRelease
    }, tx('Continue without an update', 'Продолжить без прошивки'))));
  }

  // Once after an update or a reset: the keyboard cannot tell the number of its firmware.
  function Boog75FirmwareQuestion({
    lang,
    firmware,
    busy,
    onSave
  }) {
    const tx = say(lang),
      [pick, setPick] = useState(firmware.guess);
    useEffect(() => setPick(firmware.guess), [firmware.guess]);
    return /*#__PURE__*/React.createElement("section", {
      role: "alert",
      className: "a2-card",
      "data-testid": "firmware-question",
      style: {
        borderColor: '#d99a2b'
      }
    }, /*#__PURE__*/React.createElement("h2", null, tx('Which firmware is on the keyboard now?', 'Какая прошивка сейчас в клавиатуре?')), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, tx('Aether has not received the firmware number yet. Select the installed version. This only saves its name.', 'Aether пока не получил номер прошивки. Выберите установленную версию. Сохранение названия не меняет прошивку.')), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("select", {
      className: "p-2",
      "aria-label": tx('Firmware on the keyboard', 'Прошивка в клавиатуре'),
      value: pick,
      disabled: busy,
      onChange: e => setPick(e.target.value)
    }, pick === 'unknown' && /*#__PURE__*/React.createElement("option", {
      disabled: true,
      value: "unknown"
    }, nameOf('unknown', tx)), firmware.names.map(n => /*#__PURE__*/React.createElement("option", {
      key: n,
      value: n
    }, nameOf(n, tx)))), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-btn go",
      disabled: busy || pick === 'unknown',
      onClick: () => onSave(pick, true)
    }, tx('Save and show what has changed', 'Сохранить и показать, что изменилось')), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-btn",
      disabled: busy || pick === 'unknown',
      onClick: () => onSave(pick, false)
    }, tx('Only save', 'Только сохранить'))));
  }
  const kinds = {
    mt: 'Mod Tap',
    dks: 'DKS',
    toggle: 'Toggle Key',
    socd: 'SOCD',
    rs: 'Rappy Snappy'
  };
  // All differences, equal ones together. Each part goes back only with its own button.
  function Boog75Changes({
    lang,
    changes,
    name,
    busy,
    back
  }) {
    const tx = say(lang),
      mm = v => lang === 'ru' ? String(v).replace('.', ',') : String(v);
    const keys = list => {
      if (list.length <= 40) return list.map(name).join(', ');
      const others = Array.from({
        length: 81
      }, (_, i) => i).filter(i => !list.includes(i)).map(name).join(', '); // the same said shorter
      return others ? tx(`${list.length} keys, all but ${others}`, `Клавиш ${list.length}, все кроме ${others}`) : tx('All keys', 'Все клавиши');
    };
    const assigned = (l, macro) => macro ? tx(`the macro “${macro}”`, `макрос «${macro}»`) : l === 'AdvanceKey' ? tx('an Advanced Key', 'расширенная клавиша') : l;
    const row = r => `${r.mode === 1 ? tx('Rapid Trigger off', 'без Rapid Trigger') + ' ' : r.mode === 2 ? '' : tx('Advanced Key', 'расширенная клавиша') + ' '}${mm(r.make.toFixed(1))}/${mm(r.release.toFixed(1))}`;
    const point = v => v === 0 ? tx('no own point', 'без своего порога') : mm(v === 35 ? 0.15 : v / 10) + tx(' mm', ' мм');
    const group = (list, text) => {
      const out = {};
      for (const x of list) (out[text(x)] ??= []).push(x.index);
      return Object.entries(out);
    };
    const from = (a, b) => tx(`was ${a}, now ${b}`, `было ${a}, стало ${b}`),
      fine = changes.fine;
    const special = new Set(changes.bindings.flatMap(b => b.pair || [b.target])); // these are told below, as Advanced Keys
    const parts = [['triggers', tx('Press, Release and Rapid Trigger', 'Press, Release и Rapid Trigger'), group(changes.triggers, x => from(row(x.before), row(x.after))).map(([t, l]) => [t, keys(l)])], ['keymap', tx('Assignments of keys', 'Назначения клавиш'), changes.keymap.filter(x => !special.has(x.index)).map(x => [from(assigned(x.before_label, x.before_macro), assigned(x.after_label, x.after_macro)), name(x.index)])], ['points', tx('First press points and fine tuning', 'Пороги первого нажатия и тонкая настройка'), [...group(changes.points, x => from(point(x.before), point(x.after))).map(([t, l]) => [t, keys(l)]), ...(fine.adaptive.length ? [[tx('Adaptive Rapid Trigger is switched otherwise', 'Rapid Trigger по глубине включён иначе'), keys(fine.adaptive)]] : []), ...(fine.bottom.length ? [[tx('The dead zone at the bottom is switched otherwise', 'Мёртвая зона внизу включена иначе'), keys(fine.bottom)]] : []), ...(fine.usual?.length ? [[tx('Continuous Rapid Trigger is switched otherwise', 'Continuous Rapid Trigger включён иначе') + (changes.usual_silent ? tx(', this firmware has no such choice', ', в этой прошивке выбора нет') : ''), keys(fine.usual)]] : []), ...(fine.numbers ? [[tx('The numbers on “Fine tuning” are different', 'Числа на экране «Тонкая настройка» другие'), '']] : [])]], ['layers', tx('Keys with Fn', 'Клавиши с Fn'), (changes.layers || []).map(x => [from(tx(...x.after), tx(...x.before)), ['Fn', 'Fn + Shift', 'Fn + Shift + Alt'][x.layer - 1] + ' + ' + name(x.index)])], ['light', tx('Stock light of the keyboard', 'Штатная подсветка клавиатуры'), changes.light ? [[tx('The saved light in the keyboard is different', 'Сохранённая в клавиатуре подсветка другая'), '']] : []]].filter(([,, rows]) => rows.length);
    if (changes.same && !changes.points_silent && !changes.rgb_silent) return /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3",
      "data-testid": "update-changes"
    }, tx('Everything is as in the snapshot.', 'Всё так же, как в снимке.'));
    return /*#__PURE__*/React.createElement("div", {
      className: "mt-3 space-y-4",
      "data-testid": "update-changes"
    }, parts.map(([part, title, rows]) => /*#__PURE__*/React.createElement("div", {
      key: part,
      "data-testid": 'changes-' + part,
      className: "border-t border-[var(--line)] pt-3"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2"
    }, /*#__PURE__*/React.createElement("h3", {
      className: "font-semibold mr-auto"
    }, title), changes.parts.includes(part) && /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-btn",
      disabled: busy,
      onClick: () => back([part])
    }, tx('Put this back', 'Вернуть это'))), /*#__PURE__*/React.createElement("ul", {
      className: "text-sm mt-2 space-y-1"
    }, rows.map(([text, list], i) => /*#__PURE__*/React.createElement("li", {
      key: i
    }, list && /*#__PURE__*/React.createElement("b", null, list, ": "), text))))), changes.bindings.length > 0 && /*#__PURE__*/React.createElement("div", {
      "data-testid": "changes-bindings",
      className: "border-t border-[var(--line)] pt-3"
    }, /*#__PURE__*/React.createElement("h3", {
      className: "font-semibold"
    }, tx('Advanced Keys', 'Расширенные клавиши')), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, tx('These are gone or not known for sure. Aether does not write them by itself, set them again on “Advanced Keys”:', 'Их в клавиатуре больше нет, или это неизвестно. Сам Aether их не записывает, задайте заново на экране «Расширенные клавиши»:'), " ", /*#__PURE__*/React.createElement("b", null, changes.bindings.map(b => `${kinds[b.kind] || b.kind} ${(b.pair || [b.target]).map(name).join(' / ')}`).join(', ')), ".")), changes.rgb_silent && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "text-sm text-amber-400"
    }, tx('Partial comparison. No reply about the stock light.', 'Сравнение неполное. Нет ответа о штатной подсветке.')), changes.points_silent && /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-amber-400"
    }, tx('Partial comparison. No reply about first press points.', 'Сравнение неполное. Нет ответа о порогах первого нажатия.')), changes.parts.length > 1 && /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-btn go",
      disabled: busy,
      onClick: () => back(changes.parts)
    }, tx('Put back everything on the list', 'Вернуть всё из списка')));
  }
  function Boog75Firmware({
    lang,
    busy,
    connected,
    update,
    firmware,
    name,
    status,
    work,
    compareNow,
    onCompared,
    onRestored,
    onPrepared,
    buttonClass,
    cardClass
  }) {
    const tx = say(lang);
    const [snapshot, setSnapshot] = useState(undefined),
      [file, setFile] = useState(null),
      [error, setError] = useState(''),
      [changes, setChanges] = useState(null),
      [note, setNote] = useState(''),
      [pick, setPick] = useState(firmware?.name || '');
    useEffect(() => setPick(firmware?.name || ''), [firmware?.name]);
    const take = r => {
      if (r?.snapshot !== undefined) setSnapshot(r.snapshot);
      return r;
    };
    useEffect(() => {
      let on = true;
      const f = window.pywebview?.api?.update_status;
      if (typeof f === 'function') f().then(r => {
        if (on) take(r);
      }).catch(() => {});
      return () => {
        on = false;
      };
    }, [update?.state]);
    // One call after another; the first error stays on the screen.
    const run = async (call, done) => {
      setError('');
      setNote('');
      const r = await call();
      if (!r) return null;
      if (!r.ok) {
        setError(status(r.error || 'Unknown device error'));
        return null;
      }
      take(r);
      done?.(r);
      return r;
    };
    const compare = () => run(() => work('update_compare'), r => setChanges(r.changes));
    useEffect(() => {
      if (!compareNow || busy) return;
      onCompared();
      if (snapshot === undefined || snapshot) compare();
    }, [compareNow, busy]);
    const back = async parts => {
      let r = null;
      for (const p of parts) {
        r = await run(() => work('update_restore', p), x => setChanges(x.changes));
        if (!r) break;
      }
      if (r) setNote(tx('Written and verified.', 'Записано и проверено.'));
      onRestored();
    };
    const choose = e => {
      const f = e.target.files?.[0];
      e.target.value = '';
      if (!f) return;
      setFile(null);
      setError('');
      if (f.size > 4000000) {
        setError(tx('This file is too large for a firmware.', 'Файл слишком большой для прошивки.'));
        return;
      }
      const reader = new FileReader();
      reader.onerror = () => setError(tx('The file cannot be read.', 'Файл не читается.'));
      reader.onload = () => run(() => work('update_file', f.name, String(reader.result).split(',')[1] || ''), r => setFile(r.file));
      reader.readAsDataURL(f);
    };
    const [grade, text] = file ? verdict(file, firmware?.uncertain ? null : firmware?.name, tx) : [],
      free = !update?.state;
    return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "a2-head"
    }, /*#__PURE__*/React.createElement("h1", null, tx('Firmware update', 'Подготовка к прошивке'))), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm mb-2"
    }, /*#__PURE__*/React.createElement("b", null, tx('Only for installing a new firmware, the program inside the keyboard. In everyday use nothing here is needed.', 'Нужно, только когда вы ставите новую прошивку, то есть программу внутри клавиатуры. В обычной работе здесь ничего нажимать не надо.'))), /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('Aether installs nothing by itself. It saves your settings, checks the file, steps aside while your firmware program works, and then shows what has changed.', 'Сам Aether ничего не прошивает. Он сохраняет настройки, проверяет файл, не мешает программе прошивки и потом показывает, что изменилось.')), /*#__PURE__*/React.createElement("p", {
      className: "mt-2 text-sm"
    }, tx('Both R139 and R140 report 139. Choose the version manually only if you know which one is installed. Checking a file does not change the keyboard.', 'R139 и R140 сообщают один и тот же номер 139. Укажите версию вручную, только если точно знаете, какая установлена. Проверка файла не меняет прошивку клавиатуры.')), firmware && /*#__PURE__*/React.createElement("p", {
      className: "mt-2 text-sm",
      "data-testid": "firmware-source"
    }, firmware.uncertain ? tx('The saved label may belong to a different keyboard. Until you confirm it, new snapshots and typing statistics use Unknown.', 'Сохранённая метка может относиться к другой клавиатуре. До подтверждения в новых снимках и статистике версия будет отмечена как неопределённая.') : firmware.source === 'device' ? tx('Version reported by the keyboard.', 'Номер получен от клавиатуры.') : firmware.source === 'manual' ? tx('Version selected manually.', 'Версия указана вручную.') : tx('No firmware number received.', 'Номер прошивки не получен.')), firmware?.uncertain && /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-2',
      disabled: busy,
      onClick: () => run(() => work('firmware_say', firmware.name))
    }, tx('Confirm saved label', 'Подтвердить сохранённую метку')), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("label", {
      className: "text-sm flex flex-wrap items-center gap-2"
    }, tx('Firmware on the keyboard, in your words:', 'Прошивка в клавиатуре, с ваших слов:'), " ", /*#__PURE__*/React.createElement("select", {
      className: "p-2",
      "data-testid": "firmware-name",
      disabled: busy || !firmware,
      value: pick,
      onChange: e => {
        setPick(e.target.value);
        run(() => work('firmware_say', e.target.value));
      }
    }, pick === 'unknown' && /*#__PURE__*/React.createElement("option", {
      disabled: true,
      value: "unknown"
    }, nameOf('unknown', tx)), (firmware?.names || []).map(n => /*#__PURE__*/React.createElement("option", {
      key: n,
      value: n
    }, nameOf(n, tx))))))), error && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "text-sm text-amber-400",
      "data-testid": "update-error"
    }, error), /*#__PURE__*/React.createElement("div", {
      className: "a2-cards two"
    }, /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "data-testid": "snapshot-card"
    }, /*#__PURE__*/React.createElement("h2", null, tx('1. Snapshot of the settings', '1. Снимок настроек')), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, tx('Everything that can be read from the keyboard, and what only this PC knows. It stays on this PC. The button of step 3 takes a fresh one as well.', 'Всё, что можно прочитать из клавиатуры, и то, что знает только этот компьютер. Снимок хранится здесь же. Кнопка шага 3 тоже делает свежий снимок.')), snapshot ? /*#__PURE__*/React.createElement("dl", {
      className: "grid gap-x-4 gap-y-1 text-sm mt-3",
      style: {
        gridTemplateColumns: '1fr auto'
      },
      "data-testid": "snapshot"
    }, /*#__PURE__*/React.createElement("dt", null, tx('Taken', 'Сделан')), /*#__PURE__*/React.createElement("dd", null, when(snapshot.at, lang)), /*#__PURE__*/React.createElement("dt", null, tx('Firmware then', 'Прошивка тогда')), /*#__PURE__*/React.createElement("dd", null, nameOf(snapshot.firmware, tx)), /*#__PURE__*/React.createElement("dt", null, tx('Keys with other Press and Release than after a reset', 'Клавиш, у которых Press и Release не как после сброса')), /*#__PURE__*/React.createElement("dd", null, snapshot.own), /*#__PURE__*/React.createElement("dt", null, tx('Keys with their own first press point', 'Клавиш со своим порогом первого нажатия')), /*#__PURE__*/React.createElement("dd", null, snapshot.points ?? '—'), /*#__PURE__*/React.createElement("dt", null, tx('Advanced Keys', 'Расширенных клавиш')), /*#__PURE__*/React.createElement("dd", null, snapshot.bindings)) : /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3",
      "data-testid": "no-snapshot"
    }, tx('There is no snapshot yet.', 'Снимка пока нет.')), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass + ' mt-3',
      disabled: busy || !connected || !free,
      onClick: () => run(() => work('update_snapshot'), () => {
        setChanges(null);
        setNote(tx('The snapshot is saved.', 'Снимок сохранён.'));
      })
    }, tx('Take a snapshot now', 'Сделать снимок сейчас'))), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", {
      className: "flex items-center gap-2"
    }, tx('2. The file', '2. Файл прошивки'), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('What is “2. The file”?', 'Что такое «2. Файл прошивки»?'),
      text: tx('A firmware comes as a file that ends in .hex. Aether recognises it by its contents and says which one it is, whether it fits, and whether it is known to be faulty.\n\nChoosing a file installs nothing.', 'Прошивка это файл с окончанием .hex. Aether узнаёт его по содержимому и говорит, какая это прошивка, подходит ли она и нет ли в ней известной ошибки.\n\nВыбор файла ничего не ставит.')
    })), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, tx('Choose the HEX file that you are going to install. Aether compares its SHA-256 with the list of known firmware and changes nothing.', 'Выберите файл HEX, который собираетесь ставить. Aether сверит его SHA-256 со списком известных прошивок и ничего не изменит.')), /*#__PURE__*/React.createElement("label", {
      className: buttonClass + ' inline-block mt-3',
      style: {
        position: 'relative',
        cursor: 'pointer'
      }
    }, tx('Choose a file', 'Выбрать файл'), /*#__PURE__*/React.createElement("input", {
      "data-testid": "firmware-file",
      type: "file",
      accept: ".hex",
      disabled: busy,
      style: {
        position: 'absolute',
        inset: 0,
        width: '100%',
        opacity: 0,
        cursor: 'pointer'
      },
      onChange: choose
    })), file && /*#__PURE__*/React.createElement("div", {
      className: "mt-3",
      "data-testid": "file-verdict",
      "data-verdict": file.verdict,
      role: grade === 2 ? 'alert' : 'status'
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm break-all"
    }, /*#__PURE__*/React.createElement("b", null, file.file)), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1",
      style: grade === 2 ? warn : grade === 1 ? {
        color: '#e9b353'
      } : {}
    }, grade === 2 && /*#__PURE__*/React.createElement("b", null, file.stop ? tx('Stop. ', 'Стоп. ') : tx('Careful. ', 'Осторожно. ')), text), /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-xs mt-1 break-all opacity-75"
    }, "SHA-256: ", file.sha)))), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", {
      className: "flex items-center gap-2"
    }, tx('3. Let the keyboard go', '3. Отпустить клавиатуру'), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('What is “3. Let the keyboard go”?', 'Что такое «3. Отпустить клавиатуру»?'),
      text: tx('Two programs must not talk to the keyboard during an update. With this button Aether steps aside: no light, no reading, no writing.\n\nPress it only right before you start the firmware program. Pressed by chance: “Continue without an update” brings everything back.', 'Во время обновления с клавиатурой не должны говорить две программы сразу. По этой кнопке Aether отходит в сторону: ни света, ни чтения, ни записи.\n\nНажимайте её только перед самым запуском программы прошивки. Нажали случайно: «Продолжить без прошивки» всё вернёт.')
    })), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, tx('Aether takes a snapshot, stops the light, closes USB and does not touch the keyboard until the update is over. The PC does not fall asleep by itself for up to an hour. Leave Aether open. Then start the firmware program yourself.', 'Aether сделает снимок, остановит свет, закроет USB и не будет обращаться к клавиатуре, пока обновление не закончится. Компьютер до часа не уснёт сам. Aether оставьте открытым. Потом запустите программу прошивки сами.')), free && !file && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2 text-amber-400"
    }, tx('No file is chosen, so Aether does not know what you are going to install.', 'Файл не выбран, поэтому Aether не знает, что вы собираетесь ставить.')), free && file?.stop && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2",
      style: warn
    }, tx('With this file the button is locked. Choose another one.', 'С этим файлом кнопка закрыта. Выберите другой.')), free ? /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass + ' go mt-3',
      disabled: busy || !connected || !!file?.stop,
      onClick: () => run(() => work('update_prepare'), () => {
        setChanges(null);
        onPrepared();
      })
    }, tx('Prepare for the update', 'Подготовить к прошивке')) : /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3 font-semibold",
      "data-testid": "prepared"
    }, update.state === 'update' ? tx('An update is running.', 'Идёт обновление.') : tx('Done. Now start the firmware program. When the keyboard is back, Aether asks for its number and shows what has changed.', 'Готово. Теперь запустите программу прошивки. Когда клавиатура вернётся, Aether спросит её номер и покажет, что изменилось.'))), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "mr-auto flex items-center gap-2"
    }, tx('What has changed since the snapshot', 'Что изменилось после снимка'), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('What is “What has changed since the snapshot”?', 'Что такое «Что изменилось после снимка»?'),
      text: tx('The snapshot of step 1 remembers your settings. An update can reset some of them. “Compare” reads the keyboard, lists the differences, and you choose what to put back.\n\nWhat you changed yourself after the snapshot is on the list too. That is not a fault.', 'Снимок из шага 1 помнит ваши настройки. Обновление может часть из них сбросить. «Сравнить» читает клавиатуру, показывает отличия, и вы выбираете, что вернуть.\n\nТо, что вы сами поменяли после снимка, тоже будет в списке. Это не ошибка.')
    })), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: busy || !connected || !free || !snapshot,
      onClick: compare
    }, tx('Compare', 'Сравнить'))), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, tx('Aether puts nothing back by itself, only with your button.', 'Сам Aether ничего не возвращает, только по вашей кнопке.')), note && /*#__PURE__*/React.createElement("p", {
      role: "status",
      className: "text-sm mt-2",
      "data-testid": "update-note"
    }, note), changes && /*#__PURE__*/React.createElement(Boog75Changes, {
      lang,
      changes,
      name,
      busy,
      back
    })));
  }
  window.AetherBoog75Firmware = Boog75Firmware;
  window.AetherBoog75UpdateBanner = Boog75UpdateBanner;
  window.AetherBoog75FirmwareQuestion = Boog75FirmwareQuestion;
})();