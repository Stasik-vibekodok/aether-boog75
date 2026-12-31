(() => {
  const {
    useState,
    useRef,
    useEffect
  } = React;
  const names = {
    contour: ['Contour', 'Контур'],
    comet: ['Comet', 'Комета'],
    tide: ['Tide', 'Прилив'],
    orbit: ['Orbit', 'Орбита'],
    scan: ['Scanner', 'Сканер'],
    flow: ['Wave', 'Волна'],
    pulse: ['Cycle', 'Цикл'],
    noise: ['Noise', 'Шум'],
    spiral: ['Spiral', 'Спираль']
  };
  const reactive = {
    flash: ['Key flash', 'Вспышка под клавишей'],
    ripple: ['Key ripple', 'Волна от клавиши'],
    reveal: ['Light under fingers', 'Свет под пальцами'],
    trail: ['Trail', 'След'],
    pressure: ['Light under pressure', 'Свет под давлением'],
    heat: ['Colour by depth', 'Цвет по глубине'],
    mixing: ['Colour mixing', 'Смешение цветов'],
    surge: ['Wave by strength', 'Волна по силе нажатия'],
    trigger: ['Rapid Trigger', 'Rapid Trigger']
  };
  // New in 2.3.0, drawn by boog75_shows.py.
  const added = {
    ambient: ['Screen colours', 'Цвета экрана'],
    plasma: ['Plasma', 'Плазма'],
    rings: ['Rings', 'Кольца'],
    beacon: ['Beacon', 'Маяк'],
    wheels: ['Twin wheels', 'Два колеса'],
    kaleido: ['Kaleidoscope', 'Калейдоскоп'],
    wipe: ['Colour wipe', 'Смена цвета'],
    gradient: ['Gradient', 'Градиент'],
    fire: ['Fire', 'Огонь'],
    aurora: ['Aurora', 'Северное сияние'],
    lava: ['Lava lamp', 'Лава-лампа'],
    water: ['Water', 'Вода'],
    heart: ['Heartbeat', 'Сердцебиение'],
    stars: ['Stars', 'Звёзды'],
    rain: ['Rain', 'Дождь'],
    matrix: ['Matrix', 'Матрица'],
    snow: ['Snow', 'Снег'],
    embers: ['Embers', 'Искры'],
    meteors: ['Meteors', 'Метеоры'],
    fireworks: ['Fireworks', 'Салют'],
    fireflies: ['Fireflies', 'Светлячки'],
    dna: ['DNA', 'ДНК'],
    life: ['Game of Life', 'Игра «Жизнь»'],
    cross: ['Cross', 'Крест'],
    splash: ['Rainbow splash', 'Радужный всплеск'],
    heatmap: ['Heat map', 'Тепловая карта'],
    lightning: ['Lightning', 'Молния']
  };
  // The seven effects that the stock firmware kept in the keyboard, with the names of the Lighting tab.
  const stock = {
    cycle: ['Spectrum cycle', 'Цикл спектра'],
    solid: ['Static', 'Статический'],
    wave: ['Left-right wave', 'Волна слева направо'],
    breath: ['Breathing', 'Дыхание'],
    snake: ['Snake', 'Змейка'],
    magnet: ['Magnetic radiation', 'Магнитное излучение'],
    spin: ['Rotation', 'Вращение']
  };
  const byDepth = {
    mixing: ['Without key presses the board is dark. Every press lights the next colour: red, green, blue. The deeper the key, the stronger its colour, and where two of them meet they add up: red and green give yellow.', 'Пока ничего не нажато, клавиатура тёмная. Каждое нажатие зажигает следующий цвет: красный, зелёный, синий. Чем глубже клавиша, тем сильнее её цвет, а где два цвета встречаются, они складываются: красный с зелёным дают жёлтый.'],
    magnet: ['Without key presses the board is dark. The deeper a key is pressed, the brighter it and the keys around it shine in your colour.', 'Пока ничего не нажато, клавиатура тёмная. Чем глубже нажата клавиша, тем ярче она и соседние клавиши светятся вашим цветом.'],
    pressure: ['The deeper a key is pressed, the brighter and wider its light.', 'Чем глубже нажата клавиша, тем ярче и шире свет.'],
    heat: ['The board is dim blue. The deeper a key is pressed, the warmer its colour: green, yellow, red at the bottom.', 'Клавиатура тускло-синяя. Чем глубже нажата клавиша, тем теплее цвет: зелёный, жёлтый, у самого дна красный.'],
    surge: ['Without key presses the board is dark. A light touch gives a small ring, a press to the bottom a wave over the whole board. A very quick tap gives at least a medium wave.', 'Пока ничего не нажато, клавиатура тёмная. Лёгкое касание даёт маленький круг, нажатие до упора волну на всю клавиатуру. Очень быстрый удар даёт волну не меньше средней.'],
    trigger: ['Green: the key is on. Red: it went off, by Rapid Trigger or an ordinary release. Red stays until the key is all the way up. The keyboard itself decides with its present settings. A key switched off by SOCD is red too. Fn stays dark.', 'Зелёный: клавиша сработала. Красный: отпущена, в том числе по Rapid Trigger. Красный горит, пока клавиша не поднимется до конца. Решает сама клавиатура по текущим настройкам. Клавиша, которую отключил SOCD, тоже красная. Fn не светится.']
  };
  // The same two effects in the person's own colours.
  const byDepthOwn = {
    heat: ['The board is dim in the first colour. The deeper a key is pressed, the closer its light is to the second one.', 'Клавиатура тускло светится первым цветом. Чем глубже нажата клавиша, тем ближе её свет ко второму.'],
    trigger: ['The first colour: the key is on. The second: it went off, by Rapid Trigger or an ordinary release, and stays until the key is all the way up. The keyboard itself decides with its present settings. Fn stays dark.', 'Первый цвет: клавиша сработала. Второй: отпущена, в том числе по Rapid Trigger, и горит, пока клавиша не поднимется до конца. Решает сама клавиатура по текущим настройкам. Fn не светится.']
  };
  // What an effect shows without own colours, and what its two own colours mean.
  const random = ['Random', 'Случайный'],
    running = ['Rainbow', 'Радуга'];
  const usual = {
    scan: running,
    trail: running,
    mixing: ['Red, green, blue', 'Красный, зелёный, синий'],
    flash: random,
    ripple: random,
    surge: random,
    reveal: running,
    pressure: running,
    cross: random,
    splash: ['Rainbow', 'Радуга'],
    heatmap: ['From blue to red', 'От синего к красному']
  };
  const single = [['My colour', 'Свой цвет']],
    flow = [['First', 'Первый'], ['Second', 'Второй']];
  const pairs = {
    heat: [['At rest', 'В покое'], ['At the bottom', 'У дна']],
    trigger: [['On', 'Сработала'], ['Off', 'Отпущена']],
    fire: [['Edges', 'Края'], ['Core', 'Середина']],
    aurora: [['Below', 'Снизу'], ['Above', 'Сверху']],
    lava: [['Drops', 'Капли'], ['Around them', 'Вокруг']],
    water: [['Deep', 'Глубина'], ['Crest', 'Гребень']],
    matrix: [['Tail', 'Хвост'], ['First key', 'Первая клавиша']],
    embers: [['Cooling', 'Остывают'], ['Hot', 'Горячие']],
    heatmap: [['Cool', 'Холодная'], ['Hot', 'Горячая']]
  };
  const depthNote = ['While this effect is on, Aether asks the keyboard for key depth with every frame. It is not sent anywhere and not saved, except lonely presses: they are on the “Key test” screen.', 'Пока включён этот эффект, Aether с каждым кадром спрашивает у клавиатуры глубину клавиш. Она не отправляется и никуда не записывается, кроме одиноких нажатий: они видны на экране «Проверка клавиш».'];
  const fields = ['flow', 'pulse', 'noise', 'spiral', 'plasma', 'rings', 'beacon', 'wheels', 'kaleido', 'wipe', 'gradient'];
  const twins = ['reveal', 'pressure'],
    wholeBoard = ['cycle', 'solid', 'wave', 'breath', 'spin', ...fields, 'fire', 'aurora', 'lava', 'water', 'heart', 'ambient'],
    MOST = 3;
  // The light of these can take its colours from any base (BASED in boog75_light.py). FIRST_GIVER: offered while there is no base.
  const FIRST_GIVER = 'spiral',
    basable = ['scan', 'reveal', 'pressure', 'magnet', 'trail', 'cross', 'ripple', 'splash', 'surge', 'lightning', 'flash'];
  const nothing = ['No base', 'Без основы'],
    sameColours = ['The colours are the same, so it takes the place of the other one', 'Цвета те же, поэтому он встанет на место другого'];
  // The gallery: a tab holds at most nine effects. The base is one (BOARD in boog75_light.py), effects lie on it.
  const shelves = {
    base: [['simple', ['Simple', 'Простые'], ['solid', 'gradient', 'breath', 'heart', 'pulse', 'wipe', 'ambient', 'none']], ['patterns', ['Patterns', 'Узоры'], ['flow', 'spiral', 'noise', 'plasma', 'rings', 'beacon', 'wheels', 'kaleido']], ['nature', ['Nature', 'Природа'], ['fire', 'aurora', 'lava', 'water']], ['memory', ['Stock', 'Штатные'], ['cycle', 'wave', 'spin']], ['presets', ['Painted', 'Раскраски'], []]],
    over: [['press', ['Key presses', 'Нажатия'], ['flash', 'ripple', 'cross', 'splash', 'lightning', 'trail', 'reveal', 'heatmap']], ['depth', ['Key depth', 'Глубина'], ['pressure', 'heat', 'surge', 'trigger', 'magnet', 'mixing']], ['sky', ['Sky', 'Небо'], ['stars', 'rain', 'snow', 'meteors', 'fireworks', 'fireflies', 'embers']], ['motion', ['Motion', 'Движение'], ['matrix', 'scan', 'comet', 'tide', 'orbit', 'contour', 'snake', 'dna', 'life']]]
  };
  // Single lights: over a bright base they are hardly seen.
  const onDark = ['stars', 'rain', 'snow', 'meteors', 'fireworks', 'fireflies', 'embers', 'matrix', 'dna', 'life'],
    DIM = 25;
  const shelfNotes = {
    memory: ['The effects that the keyboard itself had before Aether.', 'Эффекты, которые были в самой клавиатуре до Aether.'],
    depth: ['They follow how deep a key is pressed, not only the press.', 'Они следят за глубиной клавиши, а не только за нажатием.']
  };
  // LOOKS in boog75_light.py, for the pictures on the buttons.
  const looks = [[['Rainbow', 'Радуга'], 'ff0000 ffbf00 43ff00 00ffc4 008eff 3c00ff e200ff ff0040'], [['Ocean', 'Океан'], '0018ff 0057ff 00a0ff 00ffe0 00ff9f 00c8ff 0070ff'], [['Inferno', 'Пламя'], 'ff0000 ff3000 ff7000 ffc800 ff8000 ff2000 e00030'], [['Spring', 'Весна'], 'ff40a0 ff7000 ffd000 a0ff00 30ff50 a0ff00 ffd000 ff7000'], [['Pink', 'Розовый'], 'ff0080 ff40c0 ff00ff c000ff ff00c0'], [['Blue', 'Синий'], '0000ff 0060ff 00c0ff 00ffff 4060ff 6000ff']];
  const stripe = text => `linear-gradient(90deg,${text.split(' ').map(c => '#' + c).join(',')})`;
  const swatches = [['#ff0000', ['Red', 'Красный']], ['#ff7a00', ['Orange', 'Оранжевый']], ['#ffd400', ['Yellow', 'Жёлтый']], ['#84ff00', ['Lime', 'Салатовый']], ['#00ff47', ['Green', 'Зелёный']], ['#00ffe9', ['Turquoise', 'Бирюзовый']], ['#009fff', ['Sky blue', 'Голубой']], ['#0027ff', ['Blue', 'Синий']], ['#8100ff', ['Violet', 'Фиолетовый']], ['#ff00c0', ['Pink', 'Розовый']], ['#ffffff', ['White', 'Белый']], ['#000000', ['Dark key', 'Не светится']]];
  const sets = [[['WASD', 'WASD'], c => ['KeyW', 'KeyA', 'KeyS', 'KeyD'].includes(c)], [['Arrows', 'Стрелки'], c => /^Arrow/.test(c)], [['Letters', 'Буквы'], c => /^Key[A-Z]$/.test(c)], [['Digits', 'Цифры'], c => /^Digit/.test(c)], [['F keys', 'Ряд F'], c => /^F\d+$/.test(c)], [['All keys', 'Все клавиши'], () => true]];
  // Two effects of one group would hide or repeat each other.
  const rivals = (a, b) => [twins, wholeBoard].some(g => g.includes(a) && g.includes(b));
  // What the parameters of TUNE in boog75_light.py are called: name, limits, how the number is shown.
  const fadeSeconds = {
    flash: .675,
    ripple: 1.05,
    reveal: 1.2,
    trail: 1.05,
    pressure: .375,
    heat: .375,
    mixing: .375,
    cross: 1.05,
    splash: 1.05,
    lightning: .6
  };
  const percent = v => [`${v}%`, `${v} %`],
    comma = (v, d) => [v.toFixed(d), v.toFixed(d).replace('.', ',')];
  const hundredths = (v, k) => comma(v / 100, 2).map((s, i) => s + [' s', ' с'][i]),
    tenths = v => comma(v / 10, 1).map((s, i) => s + [' s', ' с'][i]);
  const sliders = {
    gain: [['Brightness', 'Яркость'], 5, 100, 5, percent],
    lift: [['Boost in dark scenes', 'Усиление в тёмных сценах'], 0, 200, 10, v => [`+${v}%`, `+${v} %`]],
    vivid: [['Vividness', 'Насыщенность'], 0, 100, 5, percent],
    smooth: [['Smoothness', 'Плавность'], 0, 100, 5, percent],
    speed: [['Speed', 'Скорость'], 5, 100, 5, percent],
    amount: [['Amount', 'Количество'], 5, 100, 5, percent],
    number: [['Fireflies', 'Светлячков'], 1, 8, 1, v => [`${v}`, `${v}`]],
    height: [['Height of the flames', 'Высота огня'], 5, 100, 5, percent],
    size: [['Size of the drops', 'Размер капель'], 5, 100, 5, percent],
    length: [['Length of the tail', 'Длина хвоста'], 2, 10, 1, v => [`${v} keys`, `${v} кл.`]],
    cool: [['Cooling time', 'Время остывания'], 5, 120, 5, v => [`${v} s`, `${v} с`]],
    width: [['Width of the band', 'Ширина полосы'], 1, 6, 1, v => [`${v} keys`, `${v} кл.`]],
    rate: [['Speed of the scanner', 'Скорость сканера'], 5, 40, 1, v => [`${v} keys/s`, `${v} кл./с`]],
    spread: [['Speed of the wave', 'Скорость волны'], 50, 200, 5, v => comma(v * .1754, 1).map((s, i) => s + [' keys/s', ' кл./с'][i])],
    fade: [['Fade time', 'Время затухания'], 50, 300, 5, (v, k) => hundredths(fadeSeconds[k] * v)],
    feel: [['Response to a light touch', 'Отклик на лёгкое касание'], 50, 200, 5, percent],
    base: [['Brightness at rest', 'Яркость в покое'], 0, 100, 1, percent],
    rest: [['Base at rest', 'Основа в покое'], 0, 100, 1, percent],
    low: [['Lowest brightness', 'Нижняя яркость'], 0, 90, 1, percent],
    turn: [['Time of one turn', 'Время круга'], 10, 300, 5, tenths],
    span: [['Length of the wave', 'Длина волны'], 25, 200, 5, percent],
    drift: [['Speed of change', 'Скорость перемен'], 0, 100, 1, percent],
    grain: [['Size of the spots', 'Размер пятен'], 1, 100, 1, percent],
    spin: [['Speed of turning', 'Скорость вращения'], 0, 100, 1, percent],
    twist: [['Twist', 'Закрученность'], 0, 100, 1, percent],
    arms: [['Arms', 'Рукавов'], 1, 5, 1, v => [`${v}`, `${v}`]]
  };
  // Where one effect has other limits or another name for the same number.
  const special = {
    plasma: {
      turn: [, 20, 300, 5]
    },
    kaleido: {
      turn: [, 20, 300, 5],
      span: [['Size of the pattern', 'Размер узора'], 50, 200, 5]
    },
    wipe: {
      turn: [['Time of one colour', 'Время одного цвета'], 5, 100, 1]
    },
    heart: {
      turn: [['Time of one beat', 'Время удара'], 6, 40, 1]
    },
    wheels: {
      arms: [['Rays', 'Лучей'], 1, 3, 1]
    },
    dna: {
      span: [['Length of a coil', 'Длина витка'], 50, 200, 5]
    }
  };
  special.plasma.span = special.kaleido.span;
  const sliderOf = (k, scene) => sliders[k].map((v, i) => special[scene]?.[k]?.[i] ?? v);
  // Behind the question mark of every slider.
  const notes = {
    gain: ['Brightness of this layer only. Below 100 % it is dimmer and the layer below shines through it. “Overall brightness” above changes everything at once.', 'Яркость только этого слоя. Меньше 100 %: он тусклее, и сквозь него виден слой ниже. «Общая яркость» наверху меняет всё сразу.'],
    speed: ['How fast the effect moves.', 'Как быстро движется эффект.'],
    amount: ['How many of them are on the keyboard at the same time.', 'Сколько их на клавиатуре одновременно.'],
    number: ['How many fireflies fly over the keyboard.', 'Сколько светлячков летает над клавиатурой.'],
    height: ['How high the flames rise from the bottom row.', 'Как высоко поднимается огонь от нижнего ряда.'],
    size: ['Big drops flow together, small ones float apart.', 'Большие капли сливаются, маленькие плавают отдельно.'],
    length: ['How many keys glow behind the falling one.', 'Сколько клавиш светится следом за падающей.'],
    cool: ['How long the hottest key takes to go dark when you stop pressing it.', 'За сколько погаснет самая горячая клавиша, если её больше не нажимать.'],
    width: ['How many keys wide the bright band is.', 'Сколько клавиш занимает яркая полоса.'],
    rate: ['How many keys the band passes in a second.', 'Сколько клавиш полоса проходит за секунду.'],
    spread: ['How fast the light runs away from the pressed key.', 'Как быстро свет убегает от нажатой клавиши.'],
    fade: ['How long the light of a key press lasts.', 'Сколько держится свет после нажатия.'],
    feel: ['More than 100 %: a light touch already shines brightly. Less: the light comes only near the bottom.', 'Больше 100 %: уже лёгкое касание светит ярко. Меньше: свет появляется только ближе к дну.'],
    base: ['How bright the keyboard is while no key is pressed. At 0 % it is dark.', 'Насколько ярко светится клавиатура, пока ничего не нажато. При 0 % она тёмная.'],
    rest: ['How bright the base is where the light of the effect is not. The light shows the base at full brightness, so the darker the rest, the better it is seen. One value for all effects that take their colours from the base.', 'Насколько ярко светит основа там, где нет света эффекта. Сам свет показывает основу в полную силу, поэтому чем темнее остальное, тем лучше он виден. Одно значение на все эффекты, которые берут цвета из основы.'],
    low: ['How dark it gets in between. At 0 % it goes out completely.', 'До какой яркости свет гаснет между вспышками. При 0 % он гаснет совсем.'],
    turn: ['How long it takes until the picture starts again. Less is faster.', 'Через сколько картинка начинается заново. Меньше значит быстрее.'],
    span: ['Small: many narrow stripes. Large: a few wide ones.', 'Меньше: много узких полос. Больше: несколько широких.'],
    drift: ['How fast the spots change. At 0 % they stand still.', 'Как быстро меняются пятна. При 0 % они стоят.'],
    lift: ['When the screen is dim, the keyboard shows its colours brighter, by this much to the eye. On a bright screen nothing changes, and in between the boost fades out.', 'Когда экран тусклый, клавиатура показывает его цвета ярче, на столько на глаз. На ярком экране ничего не меняется, а между ними усиление плавно убывает.'],
    vivid: ['Many dots of the screen make one key, and mixed colours turn pale. More makes them stronger again. At 0 % they are as they are.', 'На одну клавишу приходится много точек экрана, и смешанные цвета бледнеют. Больше: цвета снова сочные. При 0 % они как есть.'],
    smooth: ['How softly the light follows the screen. 0 %: at once, good for games. More: calmer, good for films.', 'Как мягко свет идёт за экраном. 0 %: сразу, удобно для игр. Больше: спокойнее, удобно для фильмов.'],
    grain: ['Small: many little spots. Large: a few big ones.', 'Меньше: много мелких пятен. Больше: несколько крупных.'],
    spin: ['How fast the arms turn. At 0 % they stand still.', 'Как быстро вращаются рукава. При 0 % они стоят.'],
    twist: ['0 %: straight rays. 100 %: a tightly wound spiral.', '0 %: прямые лучи. 100 %: туго закрученная спираль.'],
    arms: ['How many arms of light there are.', 'Сколько всего рукавов света.']
  };
  const wordy = {
    layers: ['A layer is one picture, and the ones above cover the ones below. From the bottom up: the base (it fills the whole keyboard), the keys you painted by hand, then up to three effects. Click a layer to set it up.', 'Слой это одна картинка, и верхние закрывают нижние. Снизу вверх: основа (она заполняет всю клавиатуру), клавиши, покрашенные вручную, над ними до трёх эффектов. Щёлкните слой, чтобы его настроить.'],
    overall: ['Brightness of everything that Aether draws. Every layer has its own “Brightness” as well: click the layer and look among its parameters. The brightness of the keyboard itself (Fn keys) is separate.', 'Яркость всего, что рисует Aether. У каждого слоя есть и своя «Яркость»: щёлкните слой, она среди его параметров. Яркость самой клавиатуры (клавиши с Fn) отдельная.'],
    running: ['Rainbow: every key shines in its colour of a rainbow that runs over the keyboard.\nMy own: the whole effect has the one colour you choose here.', 'Радуга: каждая клавиша светится своим цветом радуги, которая бежит по клавиатуре.\nСвой: у всего эффекта один цвет, который вы выберете здесь.'],
    random: ['Random: every press or light gets another bright colour.\nMy own: always the colour you choose here.', 'Случайный: у каждого нажатия или огонька свой яркий цвет.\nСвой: всегда цвет, который вы выберете здесь.'],
    based: ['From the base: the light of the effect shows the colours of a base at full brightness. “Take colours from” is the base that is on now, or any other one: “Plasma” under your fingers, for example, while the keyboard shines in one colour. The base that is on goes dim while it gives its own colours; another one does not change it.', 'Из основы: свет эффекта показывает цвета основы в полную силу. «Брать цвета у основы» это та, что сейчас включена, или любая другая: например, «Плазма» под пальцами, пока клавиатура светит одним цветом. Включённая основа тускнеет, пока отдаёт свои цвета, а другая её не меняет.'],
    rainbow: ['How fast the rainbow runs. All effects that show it use the same speed.', 'Как быстро бежит радуга. Скорость одна для всех эффектов, где она видна.'],
    pace: ['One speed for all effects of the tab “Stock”, and for “Snake”.', 'Одна скорость на все эффекты вкладки «Штатные» и на «Змейку».'],
    colour: ['Click the coloured box to choose a colour.', 'Щёлкните цветной прямоугольник, чтобы выбрать цвет.'],
    ambient: ['The left keys show the left side of the main screen, the top row its top. The black bars of a film are left out after two seconds.\n\nAether reads the screen up to 16 times a second, only while this effect runs. The graphics card shrinks the picture to about 60 by 33 dots, and only these reach the program, with a few more for every area of yours. They are not saved and not sent anywhere.\n\nPrograms with copy protection, for example some films, give a black picture, so the keyboard stays dark.', 'Левые клавиши показывают левую часть главного экрана, верхний ряд его верх. Чёрные полосы у фильма отбрасываются через две секунды.\n\nAether смотрит на экран до 16 раз в секунду и только пока работает этот эффект. Видеокарта сжимает картинку примерно до 60 на 33 точек, и в программу попадают только они, а для каждой вашей области ещё немного. Они не сохраняются и никуда не отправляются.\n\nПрограммы с защитой от копирования, например некоторые фильмы, отдают чёрную картинку, и клавиатура остаётся тёмной.'],
    hold: ['Usual: a press starts the light, and it fades by itself.\n\nWhile held: the light stays as long as the key is down, and goes out when you let go of it. A held “Key ripple” sends one ring after another.', 'Обычный: нажатие запускает свет, и он гаснет сам.\n\nПока нажата: свет держится, пока клавиша нажата, и пропадает, когда вы её отпускаете. «Волна от клавиши» при этом пускает кольцо за кольцом.'],
    looks: ['A palette is several colours that flow into each other. “My two colours” uses the two boxes below instead.', 'Палитра это несколько цветов, которые перетекают друг в друга. «Свои два цвета» берёт вместо неё два цвета, выбранные ниже.']
  };
  // Two ways of the light that a key press gives: `hold` in TUNE of boog75_light.py.
  const lasting = [[false, ['Usual', 'Обычный']], [true, ['While held', 'Пока нажата']]];
  const PLACES = 10,
    FIRST_PLACE = [47];
  const ways = [['←', ['Left', 'Влево']], ['→', ['Right', 'Вправо']], ['↑', ['Up', 'Вверх']], ['↓', ['Down', 'Вниз']]];
  const shapes = [['Circles', 'Круги'], ['Diamonds', 'Ромбы'], ['Arrows', 'Стрелы'], ['To both sides', 'В обе стороны']];
  const about = {
    solid: ['One colour for the whole keyboard.', 'Один цвет на всю клавиатуру.'],
    breath: ['The light slowly comes and goes.', 'Свет плавно разгорается и гаснет.'],
    cycle: ['The whole keyboard slowly goes through the rainbow.', 'Вся клавиатура плавно проходит цвета радуги.'],
    wave: ['A rainbow runs from the left to the right.', 'Радуга бежит слева направо.'],
    spin: ['Colours turn around the middle.', 'Цвета вращаются вокруг середины.'],
    snake: ['A snake crawls over all keys, row by row.', 'Змейка ползёт по всем клавишам, ряд за рядом.'],
    contour: ['Light runs along the edge of the keyboard.', 'Свет бежит по краю клавиатуры.'],
    comet: ['A bright head with a tail crosses the keyboard.', 'Яркая голова с хвостом пролетает через клавиатуру.'],
    tide: ['Light rises and falls like a tide.', 'Свет поднимается и отступает, как прилив.'],
    orbit: ['Light circles around the keys you choose. There can be ten.', 'Свет кружит вокруг выбранных клавиш. Их может быть до десяти.'],
    flash: ['The pressed key flashes and lights its neighbours.', 'Нажатая клавиша вспыхивает и освещает соседние.'],
    ripple: ['A ring runs from the pressed key over the keyboard.', 'От нажатой клавиши по клавиатуре бежит кольцо.'],
    reveal: ['The board is dim, the colours light up around the pressed key.', 'Клавиатура приглушена, цвета загораются вокруг нажатой клавиши.'],
    plasma: ['Large soft stains of colour bend and flow.', 'Большие мягкие разводы цвета изгибаются и текут.'],
    rings: ['Colours run out from the middle, or into it.', 'Цвета расходятся от середины или сходятся к ней.'],
    beacon: ['A beam of colours turns like the light of a lighthouse.', 'Луч цветов кружит, как свет маяка.'],
    wheels: ['Two wheels of colour turn on the left and on the right.', 'Слева и справа вращаются два цветных колеса.'],
    kaleido: ['Mirrored patterns open and close.', 'Зеркальные узоры раскрываются и складываются.'],
    wipe: ['One colour after another slides over the keyboard.', 'Цвета один за другим закрашивают клавиатуру.'],
    gradient: ['A smooth change of colours that stands still.', 'Плавный переход цветов, который стоит на месте.'],
    fire: ['Flames rise from the bottom row.', 'От нижнего ряда поднимается огонь.'],
    aurora: ['Curtains of northern light wander over the keyboard.', 'По клавиатуре бродят полосы северного сияния.'],
    lava: ['Drops rise, sink and flow together.', 'Капли всплывают, тонут и сливаются.'],
    ambient: ['The keyboard repeats the colours of the main screen, at the same places.', 'Клавиатура повторяет цвета главного экрана в тех же местах.'],
    water: ['Light plays on small waves.', 'Свет играет на мелких волнах.'],
    heart: ['Two beats and a pause, from the middle outwards.', 'Два удара и пауза, от середины к краям.'],
    stars: ['Random keys light up and go out.', 'Случайные клавиши загораются и гаснут.'],
    rain: ['Drops fall from the top row to the bottom.', 'Капли падают сверху вниз.'],
    matrix: ['Green signs run down, the first key is white.', 'Вниз бегут зелёные знаки, первая клавиша белая.'],
    snow: ['Flakes sink slowly and sway.', 'Снежинки медленно опускаются и качаются.'],
    embers: ['Sparks rise from the bottom and burn out.', 'Искры поднимаются снизу и догорают.'],
    meteors: ['Bright streaks fall across the keyboard.', 'Яркие полосы падают наискосок.'],
    fireworks: ['A rocket goes up and bursts into sparks.', 'Ракета взлетает и рассыпается искрами.'],
    fireflies: ['Small lights fly around, brighter and dimmer.', 'Маленькие огоньки летают и мерцают.'],
    dna: ['Two strands wind around each other.', 'Две нити обвивают друг друга.'],
    life: ['Cells are born and die by the rules of Conway’s Game of Life.', 'Клетки рождаются и умирают по правилам игры «Жизнь» Конвея.'],
    cross: ['Light runs from the key along its row and its column.', 'Свет бежит от клавиши по её ряду и столбцу.'],
    splash: ['A wide ring of rainbow runs from the pressed key. Every press starts with another colour.', 'От нажатой клавиши бежит широкое радужное кольцо. Каждое нажатие начинается с другого цвета.'],
    heatmap: ['Keys you press often get hotter: blue, green, yellow, red.', 'Чем чаще нажимаете клавишу, тем она горячее: синий, зелёный, жёлтый, красный.'],
    lightning: ['A bolt strikes from the top edge into the pressed key.', 'В нажатую клавишу сверху бьёт молния.'],
    flow: ['Colours run across the whole board.', 'Цвета бегут через всю клавиатуру.'],
    pulse: ['The whole board has one colour that slowly changes.', 'Вся клавиатура одного цвета, и он плавно меняется.'],
    noise: ['Soft spots of two colours flow into each other.', 'Мягкие пятна двух цветов перетекают друг в друга.'],
    spiral: ['Arms of light turn around the middle of the board.', 'Рукава света вращаются вокруг середины клавиатуры.'],
    scan: ['A bright band runs over the board, there and back.', 'Яркая полоса бежит по клавиатуре туда и обратно.'],
    trail: ['Only the pressed key lights up and then fades evenly.', 'Загорается только нажатая клавиша и потом равномерно гаснет.']
  };
  // Small pictures of the effects, drawn for Aether.
  const icons = {
    contour: 'M4 6h16v12H4zM14 6h6v5',
    comet: 'M4 17h3M8 15l3-1M12 12l3-2M18 7h.01M16 7a2 2 0 1 0 4 0a2 2 0 1 0-4 0',
    tide: 'M3 9c3-3 6 3 9 0s6 3 9 0M3 15c3-3 6 3 9 0s6 3 9 0',
    orbit: 'M12 4a8 8 0 1 1-7 4M11 12h2M5 5v3h3',
    ambient: 'M4 5h16v11H4zM9 20h6M12 16v4M7 8h4v5H7z',
    scan: 'M4 5v14M20 5v14M12 4v16M9 8v8M15 8v8',
    flash: 'M13 3L6 13h5l-1 8 8-11h-5z',
    ripple: 'M12 11v2M8 8a6 6 0 0 0 0 8M16 8a6 6 0 0 1 0 8M5 5a10 10 0 0 0 0 14M19 5a10 10 0 0 1 0 14',
    reveal: 'M4 12s3-5 8-5 8 5 8 5-3 5-8 5-8-5-8-5zM12 11v2',
    trail: 'M15 9h5v6h-5zM11 10v4M8 11v2M5 12h.01',
    pressure: 'M12 3v9M8 9l4 4 4-4M5 17h14M8 20h8',
    heat: 'M10 4h4v9a4 4 0 1 1-4 0zM12 9v7',
    mixing: 'M9 5a5 5 0 1 0 .01 0M15 5a5 5 0 1 0 .01 0M12 10a5 5 0 1 0 .01 0',
    surge: 'M3 15h3l3-9 4 13 3-7h5',
    trigger: 'M8 4v14M5 7l3-3 3 3M16 20V6M13 17l3 3 3-3',
    cycle: 'M5 12a7 7 0 0 1 12-5l2 2M19 5v4h-4M19 12a7 7 0 0 1-12 5l-2-2M5 19v-4h4',
    solid: 'M5 7h14v10H5z',
    wave: 'M3 12h14M13 8l4 4-4 4M20 6v12',
    breath: 'M12 8a4 4 0 1 0 .01 0M12 3v1M12 20v1M3 12h1M20 12h1M6 6l.5.5M17.5 17.5l.5.5M18 6l-.5.5M6.5 17.5L6 18',
    snake: 'M4 6h12v5H8v5h12',
    magnet: 'M6 4v8a6 6 0 0 0 12 0V4M6 8h3V4M18 8h-3V4M9 8v4a3 3 0 0 0 6 0V8',
    spin: 'M12 4v16M4 12h16M6.5 6.5l11 11M17.5 6.5l-11 11',
    flow: 'M4 5v14M8 7v10M12 5v14M16 7v10M20 5v14',
    pulse: 'M12 4a8 8 0 1 0 .01 0M12 8v4l3 2',
    noise: 'M7 5a3 3 0 1 0 .01 0M16 7a4 4 0 1 0 .01 0M8 14a4 3 0 1 0 .01 0',
    spiral: 'M12 12c0-2 3-2 3 1s-5 4-7 1 0-9 5-9 8 5 7 9-5 6-8 6',
    plasma: 'M5 9c3-5 6 3 9-1s6 0 5 4-5 2-7 6-7 1-7-3 1-3 0-6',
    rings: 'M12 10a2 2 0 1 0 .01 0M12 6.5a5.5 5.5 0 1 0 .01 0M12 3a9 9 0 1 0 .01 0',
    beacon: 'M12 12L4 6M12 12l-8 6M11 12a1 1 0 1 0 2 0a1 1 0 1 0-2 0M17 8a7 7 0 0 1 0 8M20 5a11 11 0 0 1 0 14',
    wheels: 'M7 8a4 4 0 1 0 .01 0M17 8a4 4 0 1 0 .01 0M7 8v8M3 12h8M17 8v8M13 12h8',
    kaleido: 'M12 4l4 8-4 8-4-8zM4 12l8-4 8 4-8 4z',
    wipe: 'M4 6h16v12H4zM11 6v12M7 9v6M14 12h3M16 10l2 2-2 2',
    gradient: 'M4 6h16v12H4zM8 6v12M11 6v12M13 6v12M14.500 6v12',
    fire: 'M12 3c1 4 5 6 5 11a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 3 2 3 1-3-1-6 1-10z',
    aurora: 'M4 17C5 9 7 6 9 6s2 6 4 6 2-8 7-8M4 21c3-4 6-3 9-3s5-1 7-4',
    lava: 'M8 3h8l2 18H6zM11 7a1.500 1.500 0 1 0 .01 0M13 13a2.500 2.500 0 1 0 .01 0',
    water: 'M12 4c3 4 5 6.500 5 9.500a5 5 0 0 1-10 0C7 10.500 9 8 12 4z',
    heart: 'M12 20C5 15 4 11 4 9a4 4 0 0 1 8-1 4 4 0 0 1 8 1c0 2-1 6-8 11z',
    stars: 'M10 4l1.500 4.500L16 10l-4.500 1.500L10 16l-1.500-4.500L4 10l4.500-1.500zM18 15v5M15.500 17.500h5',
    rain: 'M6 4v5M12 3v5M18 5v5M9 11v5M15 12v5M6 15v4M12 18v3',
    matrix: 'M6 4v9M6 16v.01M12 4v3M12 10v7M12 20v.01M18 4v12M18 19v.01',
    snow: 'M12 3v18M4 7.500l16 9M20 7.500l-16 9M10 4.500l2 2 2-2M10 19.500l2-2 2 2',
    embers: 'M7 20v-3M12 20v-6M17 20v-4M9 12v-2M14 10V7M7 7V6M12 4v.01',
    meteors: 'M4 20l7-7M10 13a2.500 2.500 0 1 0 5-1a2.500 2.500 0 1 0-5 1M3 13l5-5M14 21l4-4',
    fireworks: 'M12 9V4M12 15v5M9 12H4M15 12h5M10 10L6.500 6.500M14 10l3.500-3.500M10 14l-3.500 3.500M14 14l3.500 3.500',
    fireflies: 'M7 7a1.500 1.500 0 1 0 .01 0M17 5a1.500 1.500 0 1 0 .01 0M13 14a2 2 0 1 0 .01 0M3 14h.01M20 14h.01M8 19h.01M12 4h.01',
    dna: 'M7 3c0 7 10 6 10 12v6M17 3c0 7-10 6-10 12v6M8 6h8M8 18h8',
    life: 'M10 4h4v4h-4zM14 10h4v4h-4zM6 15h4v4H6zM10 15h4v4h-4zM14 15h4v4h-4z',
    cross: 'M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z',
    splash: 'M12 9a3 3 0 1 0 .01 0M12 3v2M12 19v2M3 12h2M19 12h2M5.500 5.500L7 7M17 17l1.500 1.500M18.500 5.500L17 7M7 17l-1.500 1.500',
    heatmap: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7zM6 6h3v3H6z',
    lightning: 'M14 3L6 13h5l-2 8 9-11h-6z',
    none: 'M5 5l14 14M12 4a8 8 0 1 0 .01 0',
    paint: 'M14 4l6 6-8 8H8v-4zM4 20h16'
  };
  const Icon = ({
    name
  }) => /*#__PURE__*/React.createElement("svg", {
    "aria-hidden": "true",
    viewBox: "0 0 24 24",
    width: "20",
    height: "20",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: "1.6",
    strokeLinecap: "round",
    strokeLinejoin: "round",
    style: {
      flex: 'none'
    }
  }, /*#__PURE__*/React.createElement("path", {
    d: icons[name]
  }));
  const mixNote = ['With “Rapid Trigger” the key itself shows on and off, and the other effects are seen around it.', 'Вместе с «Rapid Trigger» сама клавиша показывает срабатывание, а остальные эффекты видны вокруг неё.'];
  const seesKeys = ['While such an effect is on, Aether sees which key of this keyboard is pressed. It is not sent anywhere and not saved, except lonely presses: they are on the “Key test” screen.', 'Пока включён такой эффект, Aether видит, какая клавиша этой клавиатуры нажата. Это не отправляется и никуда не записывается, кроме одиноких нажатий: они видны на экране «Проверка клавиш».'];
  const states = {
    off: ['Off', 'Выключено'],
    starting: ['Starting…', 'Запуск…'],
    running: ['Running on the keyboard', 'Работает на клавиатуре'],
    settings: ['Paused while settings are read or written. Resumes by itself.', 'Пауза, пока читаются или записываются настройки. Продолжится само.'],
    yielded: ['The keyboard took the light back, for example because of Fn. The effect returns by itself.', 'Клавиатура забрала управление светом, например из-за Fn. Эффект вернётся сам.'],
    offline: ['Keyboard not found. Waiting for it to be connected.', 'Клавиатура не найдена. Жду подключения.'],
    update: ['A firmware update is running. The light waits for the keyboard.', 'Идёт обновление прошивки. Свет ждёт, когда вернётся клавиатура.'],
    prepared: ['The keyboard is let go for a firmware update. The light waits.', 'Клавиатура отпущена для прошивки. Свет ждёт.'],
    reconnecting: ['No answer from the keyboard. Reconnecting…', 'Клавиатура не ответила. Подключаюсь заново…']
  };
  const waiting = {
    mode: ['Effects need the “Left-right wave” mode in the keyboard. Choose it on “Keyboard memory” and apply it.', 'Для эффектов в клавиатуре должна быть выбрана «Волна слева направо». Выберите её на странице «Память клавиатуры» и примените.'],
    lights_off: ['The light is turned off in the keyboard. Turn it on there or on “Keyboard memory”.', 'Свет выключен в самой клавиатуре. Включите его там или на странице «Память клавиатуры».']
  };
  const halted = {
    firmware: ['This keyboard did not confirm firmware R104 or newer. Nothing was sent to its lighting.', 'Клавиатура не подтвердила прошивку R104 или новее. На подсветку ничего не отправлено.'],
    locked: ['Write Lock is active after a settings error, so effects are blocked.', 'Включена блокировка записи после ошибки настроек, поэтому эффекты запрещены.'],
    link: ['The connection failed several times in a row. Reconnect the keyboard and turn the effects on again.', 'Связь сорвалась несколько раз подряд. Переподключите клавиатуру и включите эффекты снова.']
  };
  // The frame that is on the keyboard now, {frame,scenes}, or null while the keyboard shows its own light.
  // Every call waits for the next frame, so the picture changes together with the keys.
  function useLive(active) {
    const [shown, setShown] = useState(null);
    useEffect(() => {
      if (!active || typeof window.pywebview?.api?.light_frame !== 'function') {
        setShown(null);
        return;
      }
      let on = true,
        timer = 0,
        after = 0;
      const ask = async () => {
        let wait = 300;
        if (!document.hidden) try {
          const r = await window.pywebview.api.light_frame(after);
          if (!on) return;
          if (r?.ok && r.live) {
            after = r.number;
            wait = 0;
            setShown(old => old && old.frame === r.frame && old.scenes.join() === r.scenes.join() ? old : {
              frame: r.frame,
              scenes: r.scenes
            });
          } else setShown(null);
        } catch (e) {
          if (on) setShown(null);
        }
        if (on) timer = setTimeout(ask, wait);
      };
      ask();
      return () => {
        on = false;
        clearTimeout(timer);
      };
    }, [active]);
    return shown;
  }
  // Colour of key i for the screen: an LED is linear, a screen is not. null: the LED is off.
  const screenColour = (frame, i) => {
    const c = [0, 2, 4].map(j => parseInt(frame.substr(6 * i + j, 2), 16));
    return c.some(Boolean) ? c.map(v => Math.round(255 * Math.sqrt(v / 255))) : null;
  };
  // The keyboard at the top. While effects run it repeats the real one, otherwise it plays an example.
  function Picture({
    frames,
    pace,
    active,
    lang,
    mask,
    onPaint,
    tools,
    pick
  }) {
    const layout = window.AetherBoog75PreviewLayout,
      live = useLive(active),
      playing = !live && !!frames,
      [step, setStep] = useState(0);
    useEffect(() => {
      if (!playing) return;
      const id = setInterval(() => {
        if (!document.hidden) setStep(n => (n + 1) % frames.length);
      }, pace);
      return () => clearInterval(id);
    }, [playing, frames, pace]);
    const frame = live ? live.frame : frames?.[step % frames.length];
    if (pick) return /*#__PURE__*/React.createElement("div", {
      "data-testid": "light-board"
    }, /*#__PURE__*/React.createElement(window.AetherBoog75Board, {
      layout: layout,
      label: pick.label,
      view: i => pick.view(i, frame ? screenColour(frame, i) : null),
      selected: pick.selected,
      onKey: i => pick.onKeys([i]),
      onArea: pick.single ? null : pick.onKeys
    }), /*#__PURE__*/React.createElement("p", {
      className: "a2-hint on",
      "data-board-note": "",
      style: {
        marginTop: 8
      }
    }, pick.hint));
    if (onPaint) {
      const view = i => {
        const own = mask.on && mask.keys[i],
          c = own ? [1, 3, 5].map(j => parseInt(own.substr(j, 2), 16)) : frame ? screenColour(frame, i) : null,
          lum = c ? c[0] * .299 + c[1] * .587 + c[2] * .114 : 0;
        return {
          ...(c ? {
            colour: `rgb(${c.join(',')})`,
            ink: lum > 130 ? '#10151b' : '#fff'
          } : {}),
          badge: mask.keys[i] ? '●' : '',
          label: (lang === 'ru' ? 'Покрасить ' : 'Paint ') + window.AetherBoog75PreviewLayout.find(k => Number(k.index) === i).name
        };
      };
      return /*#__PURE__*/React.createElement("div", {
        "data-testid": "light-board"
      }, /*#__PURE__*/React.createElement(window.AetherBoog75Board, {
        layout: layout,
        label: lang === 'ru' ? 'Клавиши для раскраски' : 'Keys to paint',
        view: view,
        onKey: i => onPaint([i]),
        onArea: onPaint
      }), /*#__PURE__*/React.createElement("p", {
        className: "a2-hint on",
        "data-board-note": "",
        style: {
          marginTop: 8
        }
      }, lang === 'ru' ? 'Щёлкните клавишу или обведите несколько рамкой' : 'Click a key, or draw a frame around several'), tools);
    }
    return /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement(window.AetherBoog75Case, {
      "aria-hidden": "true"
    }, layout.map(k => {
      const c = frame ? screenColour(frame, Number(k.index)) : null,
        lum = c ? c[0] * .299 + c[1] * .587 + c[2] * .114 : 0;
      return /*#__PURE__*/React.createElement("span", {
        key: k.index,
        "data-light": k.index,
        className: "a2-key",
        style: {
          ...window.AetherBoog75Key.pos(k),
          ...(c ? {
            background: `rgb(${c.join(',')})`,
            color: lum > 130 ? '#10151b' : '#fff'
          } : {})
        }
      }, /*#__PURE__*/React.createElement("span", {
        className: "a2-key-name"
      }, window.AetherBoog75Key.name(k)));
    })), /*#__PURE__*/React.createElement("p", {
      "data-testid": "light-picture",
      "data-live": live ? '1' : '0',
      className: "text-xs opacity-75 mt-2"
    }, (live ? ['The same light as on the keyboard, at the same moment.', 'То же, что сейчас на клавиатуре, в тот же момент.'] : ['An example of the effect. The keyboard is not showing it now.', 'Пример эффекта. На клавиатуре его сейчас нет.'])[lang === 'ru' ? 1 : 0]));
  }
  function Boog75Light({
    buttonClass,
    cardClass,
    lang
  }) {
    const tx = p => p ? p[lang === 'ru' ? 1 : 0] : '',
      ask = (what, text) => /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
        label: tx([`What is “${what}”?`, `Что такое «${what}»?`]),
        text: tx(text)
      });
    const [light, setLight] = useState(null),
      [error, setError] = useState(''),
      [pending, setPending] = useState(false);
    const [frames, setFrames] = useState(null),
      [level, setLevel] = useState(null),
      [speed, setSpeed] = useState(null),
      [pace, setPace] = useState(75),
      [drafts, setDrafts] = useState({}),
      [stockSpeed, setStockSpeed] = useState(null),
      [focus, setFocus] = useState(null),
      [brush, setBrush] = useState('#ff0000'),
      [draftMask, setDraftMask] = useState(null),
      [past, setPast] = useState([]),
      [knobs, setKnobs] = useState({}),
      [gains, setGains] = useState({}),
      [shelf, setShelf] = useState(null);
    const wanted = useRef(null),
      strokes = useRef(0),
      newest = useRef(null);
    const paintTimer = useRef(0),
      unsent = useRef({}),
      knobTimer = useRef(0),
      turned = useRef({}),
      gainTimer = useRef(0),
      dimmed = useRef({});
    const alive = useRef(true),
      request = useRef(0);
    const api = window.pywebview?.api;
    const accept = (r, id) => {
      if (!alive.current || id !== request.current) return;
      if (r?.ok) {
        setLight(r.light);
        setError('');
      } else setError(r?.error || '—');
    };
    const run = async (fn, ...args) => {
      const id = ++request.current;
      setPending(true);
      try {
        const r = await window.pywebview.api[fn](...args);
        accept(r, id);
        return r;
      } catch (e) {
        if (alive.current) setError(String(e.message || e));
      } finally {
        if (alive.current) setPending(false);
      }
    };
    const scenes = light?.scenes || (light ? [light.scene] : []),
      several = scenes.length > 1;
    const has = k => scenes.includes(k),
      any = set => scenes.some(k => k in set);
    // Two effects of one group replace each other: so there is one base.
    const after = (list, k) => list.includes(k) ? list.filter(s => s !== k) : [...list.filter(s => !rivals(k, s)), k];
    const fits = list => list.length > 0 && list.filter(k => !wholeBoard.includes(k)).length <= MOST;
    const allowed = k => fits(after(scenes, k));
    const [tuning, setTuning] = useState(false),
      areasFrom = useRef('base'); // tuning: the card shows the base that gives an effect its colours
    const show = k => {
      setFocus(k);
      setShelf(null);
      setChoosing(false);
      setTuning(false);
    };
    const choose = async k => {
      setChoosing(false);
      setTuning(false);
      const whole = wholeBoard.includes(k);
      // Every key is painted, so no base would be seen: choosing one hides the painting, it is not lost.
      if (whole && covered) await putMask({
        ...mask,
        on: false
      });
      if (whole && has(k)) return;
      if (!whole) {
        setFocus(has(k) ? 'add' : k);
        setShelf(has(k) ? tab[0] : null);
      } // the tab stays in sight
      return toggle(k);
    };
    const toggle = async k => {
      const next = after(wanted.current || scenes, k);
      if (!fits(next)) return;
      wanted.current = next;
      const r = await run('light_set', {
        scenes: next
      });
      if (wanted.current === next) wanted.current = null;
      return r;
    };
    // Painting answers at once, the keyboard follows. `newest` is there for a stroke made before the window is drawn again.
    const mask = draftMask || light?.mask || {
        on: true,
        keys: {}
      },
      count = Object.keys(mask.keys).length,
      covered = !!mask.on && count === 81;
    const putMask = async (next, back) => {
      const was = newest.current || mask,
        id = ++strokes.current;
      newest.current = next;
      setDraftMask(next);
      setPast(p => back ? p.slice(0, -1) : [...p, was].slice(-30));
      await run('light_set', {
        mask: next
      });
      if (alive.current && id === strokes.current) {
        newest.current = null;
        setDraftMask(null);
      }
    };
    const areas = window.AetherBoog75UseAreas(light, change => run('light_set', change));
    // The same for the keys that "Orbit" circles around.
    const [draftPlaces, setDraftPlaces] = useState(null),
      [choosing, setChoosing] = useState(false),
      lastPlaces = useRef(null),
      moves = useRef(0),
      places = draftPlaces || light?.orbits || FIRST_PLACE;
    const putPlaces = async next => {
      const id = ++moves.current;
      lastPlaces.current = next;
      setDraftPlaces(next);
      await run('light_set', {
        orbits: next
      });
      if (alive.current && id === moves.current) {
        lastPlaces.current = null;
        setDraftPlaces(null);
      }
    };
    const touchPlace = ([i]) => {
      const now = lastPlaces.current || places;
      if (now.includes(i)) putPlaces(now.filter(k => k !== i));else if (now.length < PLACES) putPlaces([...now, i]);
    };
    const paintKeys = list => {
      const now = newest.current || mask,
        keys = {
          ...now.keys
        };
      for (const i of list) {
        if (brush) keys[i] = brush;else delete keys[i];
      }
      if (JSON.stringify(keys) !== JSON.stringify(now.keys) || !now.on) putMask({
        on: true,
        keys
      });
    };
    useEffect(() => {
      alive.current = true;
      let timer = 0;
      const poll = async () => {
        if (!document.hidden && typeof window.pywebview?.api?.light_status === 'function') {
          const id = request.current;
          try {
            accept(await window.pywebview.api.light_status(lang), id);
          } catch (e) {}
        }
        if (alive.current) timer = setTimeout(poll, 700);
      };
      poll();
      return () => {
        alive.current = false;
        clearTimeout(timer);
      };
    }, [lang]);
    useEffect(() => {
      if (light) setLevel(light.level);
    }, [light?.level]);
    useEffect(() => {
      if (light) setSpeed(light.speed);
    }, [light?.speed]);
    useEffect(() => {
      if (light) setStockSpeed(light.pace);
    }, [light?.pace]);
    const paintKey = JSON.stringify(light?.paint);
    // The keyboard side has answered: only colours that are still on their way differ from it.
    useEffect(() => setDrafts({
      ...unsent.current
    }), [paintKey]);
    useEffect(() => () => {
      clearTimeout(paintTimer.current);
      clearTimeout(knobTimer.current);
      clearTimeout(gainTimer.current);
    }, []);
    // The colour window reports every small move of the mouse. Send the last one.
    const paint = (scene, own, colours, wait) => {
      unsent.current = {
        ...unsent.current,
        [scene]: {
          own,
          colours
        }
      };
      setDrafts(d => ({
        ...d,
        [scene]: {
          own,
          colours
        }
      }));
      clearTimeout(paintTimer.current);
      const send = () => {
        const change = unsent.current;
        unsent.current = {};
        run('light_set', {
          paint: change
        });
      };
      if (wait) paintTimer.current = setTimeout(send, wait);else send();
    };
    const tuneKey = JSON.stringify(light?.tune),
      maskKey = JSON.stringify(light?.mask),
      gainKey = JSON.stringify(light?.gains);
    useEffect(() => setGains({
      ...dimmed.current
    }), [gainKey]);
    const gainOf = k => gains[k] ?? light?.gains?.[k] ?? 100;
    const dim = (k, v, wait) => {
      dimmed.current = {
        ...dimmed.current,
        [k]: v
      };
      setGains(g => ({
        ...g,
        [k]: v
      }));
      clearTimeout(gainTimer.current);
      const send = () => {
        const all = dimmed.current;
        dimmed.current = {};
        run('light_set', {
          gains: all
        });
      };
      if (wait) gainTimer.current = setTimeout(send, wait);else send();
    };
    // Which effects take their colours from a base, from which one, and how bright the base that is on is at rest.
    const [draftBased, setDraftBased] = useState(null),
      lastBased = useRef(null),
      basedTimer = useRef(null),
      based = draftBased || {
        ...(light?.based || {
          rest: 12,
          list: []
        }),
        donors: light?.donors || {}
      };
    const lend = (change, wait) => {
      const next = {
        ...(lastBased.current || based),
        ...change
      };
      lastBased.current = next;
      setDraftBased(next);
      clearTimeout(basedTimer.current);
      const {
          donors,
          ...doc
        } = next,
        send = async () => {
          await run('light_set', {
            based: doc,
            donors
          });
          if (alive.current && lastBased.current === next) {
            lastBased.current = null;
            setDraftBased(null);
          }
        };
      if (wait) basedTimer.current = setTimeout(send, wait);else send();
    };
    // Caps Lock on its key. The colour window reports every small move of the mouse, only the last one is sent.
    const [draftCaps, setDraftCaps] = useState(null),
      lastCaps = useRef(null),
      capsTimer = useRef(null),
      capsNow = draftCaps || light?.caps;
    const showCaps = (change, wait) => {
      const next = {
        ...(lastCaps.current || capsNow),
        ...change
      };
      lastCaps.current = next;
      setDraftCaps(next);
      clearTimeout(capsTimer.current);
      const send = async () => {
        await run('light_set', {
          caps: next
        });
        if (alive.current && lastCaps.current === next) {
          lastCaps.current = null;
          setDraftCaps(null);
        }
      };
      if (wait) capsTimer.current = setTimeout(send, wait);else send();
    };
    useEffect(() => setKnobs({
      ...turned.current
    }), [tuneKey]);
    const tune = (scene, change, wait) => {
      const add = o => ({
        ...o,
        [scene]: {
          ...o[scene],
          ...change
        }
      });
      turned.current = add(turned.current);
      setKnobs(add);
      clearTimeout(knobTimer.current);
      const send = () => {
        const all = turned.current;
        turned.current = {};
        run('light_set', {
          tune: all
        });
      };
      if (wait) knobTimer.current = setTimeout(send, wait);else send();
    };
    useEffect(() => {
      if (!light) return;
      let current = true;
      window.pywebview.api.light_preview(scenes, light.level).then(r => {
        if (current && r?.ok) {
          setFrames(r.frames);
          setPace(r.step);
        }
      }).catch(() => {});
      return () => {
        current = false;
      };
    }, [scenes.join(), maskKey, light?.level, light?.speed, light?.rainbow, paintKey, tuneKey, gainKey, light?.pace, light?.orbits.join(), JSON.stringify([light?.based, light?.donors, light?.given])]);
    const message = light && (light.asleep ? ['Asleep. Any key of this keyboard except Fn wakes it.', 'Свет спит. Проснётся от любой клавиши этой клавиатуры, кроме Fn.'] : light.state === 'waiting' ? waiting[light.detail] : light.state === 'halted' ? halted[light.detail] : states[light.state]);
    const problem = light && ['waiting', 'halted', 'offline'].includes(light.state);
    const canRestart = light?.enabled && light.state === 'halted';
    const title = k => tx(names[k] || reactive[k] || stock[k] || added[k]),
      drawn = light?.order || scenes,
      base = drawn.find(k => wholeBoard.includes(k)),
      over = drawn.filter(k => k !== base);
    const given = light?.given || {},
      sources = Object.values(given),
      nowOn = covered ? 'paint' : base,
      taken = over.filter(k => given[k] && given[k] === nowOn);
    const part = ['paint', 'add', 'base', ...(base === 'ambient' || sources.includes('ambient') ? ['areas'] : [])].includes(focus) || over.includes(focus) ? focus : 'base';
    // `giver`: the base chosen by name for the effect of this card.
    const giver = over.includes(part) && based.list.includes(part) && based.donors[part] || '',
      tuned = tuning && !!giver && giver !== base,
      shown = tuned ? giver : part === 'base' ? base : over.includes(part) ? part : undefined;
    // While places are chosen, the big keyboard shows the running light and the number of every place.
    const around = part === 'orbit' && choosing ? {
      label: tx(['Keys that the light circles around', 'Клавиши, вокруг которых кружит свет']),
      selected: new Set(places),
      onKeys: touchPlace,
      single: true,
      hint: places.length < PLACES ? tx([`Click a key, and light circles around it. Chosen: ${places.length} of ${PLACES}`, `Щёлкните клавишу, и свет закружит вокруг неё. Выбрано: ${places.length} из ${PLACES}`]) : tx([`All ${PLACES} places are chosen. Click one of them to remove it`, `Выбраны все ${PLACES} мест. Щёлкните любое из них, чтобы убрать`]),
      view: (i, c) => {
        const n = places.indexOf(i),
          lum = c ? c[0] * .299 + c[1] * .587 + c[2] * .114 : 0;
        return {
          ...(c ? {
            colour: `rgb(${c.join(',')})`,
            ink: lum > 130 ? '#10151b' : '#fff'
          } : {}),
          badge: n >= 0 ? String(n + 1) : '',
          label: tx(['Choose ', 'Выбрать ']) + window.AetherBoog75PreviewLayout.find(k => Number(k.index) === i).name
        };
      }
    } : null;
    const values = {
        ...light?.tune?.[shown],
        ...knobs[shown]
      },
      ordinary = light?.usual?.[shown] || {};
    const rack = part === 'base' ? shelves.base : shelves.over,
      home = rack.find(([,, list]) => list.includes(part === 'base' ? base || 'none' : part)) || rack[0];
    const tab = rack.find(([id]) => id === (shelf || (part === 'base' && covered ? 'presets' : ''))) || home;
    // Over another effect the board at rest is that other effect.
    const lowest = drawn[0] === shown,
      fromBase = !!given[shown],
      sharing = taken.includes(shown),
      knobsShown = Object.keys(ordinary).filter(k => sliders[k] && (k !== 'base' || lowest && !sharing || values.inverted) && (k !== 'fade' || !values.hold));
    const own = light?.paint.find(p => p.scene === shown),
      colouring = own && (drafts[shown] || own);
    const factory = light?.usual_paint?.[shown];
    const colourChanged = factory && colouring && (colouring.own !== factory.own || colouring.colours.some((c, i) => c !== factory.colours[i]));
    const linked = based.list.includes(shown) || !!based.donors[shown];
    const changed = colourChanged || linked || gainOf(shown) !== 100 || Object.keys(ordinary).some(k => values[k] !== ordinary[k]) || shown === 'orbit' && places.join() !== FIRST_PLACE.join();
    const resetShown = async () => {
      // Submit one update. A pending colour-picker event must not undo the reset.
      const changes = {};
      const flush = (key, timer, queue, setDraft, value) => {
        clearTimeout(timer.current);
        const batch = {
          ...queue.current
        };
        if (value !== undefined) batch[shown] = value;
        if (Object.keys(batch).length) changes[key] = batch;
        queue.current = {};
        setDraft(batch);
      };
      flush('paint', paintTimer, unsent, setDrafts, factory);
      flush('tune', knobTimer, turned, setKnobs, Object.keys(ordinary).length ? ordinary : undefined);
      flush('gains', gainTimer, dimmed, setGains, gainOf(shown) !== 100 ? 100 : undefined);
      if (linked) {
        clearTimeout(basedTimer.current);
        const {
          [shown]: removed,
          ...donors
        } = based.donors;
        changes.based = {
          rest: based.rest,
          list: based.list.filter(k => k !== shown)
        };
        changes.donors = donors;
        lastBased.current = null;
        setDraftBased(null);
      }
      if (shown === 'orbit') {
        changes.orbits = FIRST_PLACE;
        lastPlaces.current = null;
        setDraftPlaces(null);
      }
      await run('light_set', changes);
      if (alive.current) {
        setDrafts({
          ...unsent.current
        });
        setKnobs({
          ...turned.current
        });
        setGains({
          ...dimmed.current
        });
      }
    };
    const slider = (k, scene, value, turnTo) => {
      const [label, min, max, step, write] = sliderOf(k, scene),
        name = tx(label);
      return /*#__PURE__*/React.createElement("div", {
        key: scene + k,
        className: "mt-4 text-sm"
      }, /*#__PURE__*/React.createElement("div", {
        className: "a2-fx-row"
      }, /*#__PURE__*/React.createElement("span", null, name), ask(name, notes[k]), /*#__PURE__*/React.createElement("span", {
        "data-testid": 'light-' + k,
        className: "font-mono"
      }, tx(write(value, scene)))), /*#__PURE__*/React.createElement("input", {
        "aria-label": name,
        type: "range",
        min: min,
        max: max,
        step: step,
        value: value,
        disabled: !light,
        onChange: e => turnTo(Number(e.target.value)),
        className: "w-full mt-1"
      }));
    };
    // “Gradient” stands still. The same colours that run are “Wave”; its own two colours are known only once it is on.
    const makeRun = async () => {
      const {
        own: mine,
        colours
      } = colouring;
      tune('flow', {
        look: values.look,
        way: values.vertical ? 3 : 1
      });
      const now = (await choose('flow'))?.light?.paint.find(p => p.scene === 'flow');
      if (alive.current && now && (mine || now.own)) paint('flow', mine, mine ? colours : now.colours);
    };
    const presets = /*#__PURE__*/React.createElement(window.AetherBoog75Presets, {
      lang: lang,
      mask: mask,
      disabled: !light,
      onPick: keys => putMask({
        on: true,
        keys
      })
    });
    const at_ = k => part === k || part === 'areas' && areasFrom.current === k; // the layer whose card is open
    const at = k => gainOf(k) < 100 ? ` · ${tx(percent(gainOf(k)))}` : '';
    const mark = on => buttonClass + (on ? ' ring-2 ring-[var(--accent)]' : '');
    const brushes = /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": tx(['Brush', 'Кисть']),
      className: "flex flex-wrap items-center justify-center gap-2 mt-3"
    }, swatches.map(([c, n]) => /*#__PURE__*/React.createElement("button", {
      key: c,
      type: "button",
      className: 'a2-swatch' + (brush === c ? ' on' : ''),
      "aria-label": tx(n),
      title: tx(n),
      "aria-pressed": brush === c,
      style: {
        background: c
      },
      onClick: () => setBrush(c)
    })), /*#__PURE__*/React.createElement("label", {
      className: "flex items-center gap-2 text-sm"
    }, tx(['Other', 'Другой']), /*#__PURE__*/React.createElement("input", {
      type: "color",
      "aria-label": tx(['Other colour', 'Другой цвет']),
      value: brush || '#ffffff',
      onChange: e => setBrush(e.target.value),
      className: "h-9 w-14 rounded"
    })), /*#__PURE__*/React.createElement("button", {
      type: "button",
      "aria-pressed": !brush,
      className: mark(!brush),
      onClick: () => setBrush('')
    }, tx(['Eraser', 'Ластик'])), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: !past.length,
      onClick: () => {
        putMask(past[past.length - 1], true);
      }
    }, tx(['Undo', 'Отменить'])));
    const fnDim = !!light?.enabled && light.brightness != null && light.brightness < 9,
      // told beside the slider, or the dark keyboard would be a riddle
      fnLine = /*#__PURE__*/React.createElement("p", {
        "data-testid": "light-fn",
        className: 'text-xs mt-2 ' + (fnDim ? 'text-amber-400' : 'opacity-75')
      }, light?.brightness === 0 ? tx(['Fn + ↓ has turned the light down to 0. Fn + ↑ brings it back.', 'Свет погашен до 0 клавишами Fn + ↓. Вернуть его можно клавишами Fn + ↑.']) : /*#__PURE__*/React.createElement(React.Fragment, null, tx(['Fn + ↓ and Fn + ↑ make the light darker and brighter on the keyboard itself', 'Fn + ↓ и Fn + ↑ делают свет темнее и ярче прямо на клавиатуре']), light?.brightness != null ? `: ${light.brightness}/9` : '', "."));
    return /*#__PURE__*/React.createElement(React.Fragment, null, typeof api?.light_status !== 'function' ? /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("p", null, tx(['Available in the desktop app only.', 'Доступно только в программе для Windows.']))) : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(Picture, {
      frames: frames,
      pace: pace,
      active: !!light?.enabled,
      lang: lang,
      mask: mask,
      onPaint: part === 'paint' && light ? paintKeys : null,
      tools: brushes,
      pick: part === 'areas' && light ? window.AetherBoog75AreaBoard(areas, lang) : around
    }), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center justify-between gap-3"
    }, /*#__PURE__*/React.createElement("div", {
      role: "status",
      "data-testid": "light-state",
      className: 'text-sm' + (problem ? ' text-amber-400' : '')
    }, /*#__PURE__*/React.createElement("strong", null, tx(message))), /*#__PURE__*/React.createElement("button", {
      "data-testid": "light-toggle",
      className: buttonClass + (light?.enabled && !canRestart ? '' : ' go'),
      disabled: !light || pending,
      onClick: () => run('light_set', {
        enabled: canRestart || !light.enabled
      })
    }, light?.enabled ? canRestart ? tx(['Try again', 'Попробовать снова']) : tx(['Turn effects off', 'Выключить эффекты']) : tx(['Turn effects on', 'Включить эффекты']))), error && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "text-sm text-red-400 mt-2"
    }, error), light?.off_unsaved && /*#__PURE__*/React.createElement("div", {
      role: "alert",
      "data-testid": "light-off-unsaved",
      className: "text-sm mt-2"
    }, tx(['Effects are off for now. Save again to keep them off after restart.', 'Эффекты выключены до перезапуска. Сохраните выбор повторно.']), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: pending,
      onClick: () => run('light_set', {
        enabled: false
      })
    }, tx(['Retry saving', 'Повторить сохранение']))), /*#__PURE__*/React.createElement("div", {
      className: "flex items-center gap-3 mt-3 text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "a2-fx-row"
    }, tx(['Overall brightness', 'Общая яркость']), ask(tx(['Overall brightness', 'Общая яркость']), wordy.overall)), /*#__PURE__*/React.createElement("input", {
      "aria-label": tx(['Overall brightness', 'Общая яркость']),
      type: "range",
      min: "10",
      max: "100",
      step: "5",
      value: level ?? 60,
      disabled: !light,
      onChange: e => {
        const v = Number(e.target.value);
        setLevel(v);
        run('light_set', {
          level: v
        });
      },
      className: "flex-1 accent-[var(--accent)]"
    }), /*#__PURE__*/React.createElement("span", {
      className: "font-mono w-12 text-right"
    }, level ?? 60, "%")), fnDim && fnLine), /*#__PURE__*/React.createElement("div", {
      className: "a2-fx"
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-fx-grid"
    }, /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "aria-label": tx(['Layers', 'Слои'])
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-fx-row"
    }, /*#__PURE__*/React.createElement("h2", null, tx(['Layers', 'Слои'])), ask(tx(['Layers', 'Слои']), wordy.layers)), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-col gap-2 mt-3",
      "data-testid": "light-stack"
    }, /*#__PURE__*/React.createElement("div", {
      className: 'a2-fx-layer' + (at_('base') ? ' on' : '')
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      "data-part": "base",
      className: "a2-fx-pick",
      "aria-current": at_('base'),
      disabled: !light,
      onClick: () => show('base')
    }, /*#__PURE__*/React.createElement(Icon, {
      name: base || 'none'
    }), /*#__PURE__*/React.createElement("span", null, /*#__PURE__*/React.createElement("small", null, tx(['Base', 'Основа']), base && at(base)), /*#__PURE__*/React.createElement("b", null, base ? title(base) : tx(nothing))))), /*#__PURE__*/React.createElement("div", {
      className: 'a2-fx-layer' + (part === 'paint' ? ' on' : '')
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      "data-part": "paint",
      className: "a2-fx-pick",
      "aria-current": part === 'paint',
      disabled: !light,
      onClick: () => show('paint')
    }, /*#__PURE__*/React.createElement(Icon, {
      name: "paint"
    }), /*#__PURE__*/React.createElement("span", null, /*#__PURE__*/React.createElement("small", null, tx(['Painted by hand', 'Раскраска вручную']), count > 0 && at('paint')), /*#__PURE__*/React.createElement("b", null, !count ? tx(['Nothing yet', 'Пока ничего']) : mask.on ? window.AetherBoog75PresetName(mask.keys, lang) || tx([`Keys: ${count}`, `Клавиш: ${count}`]) : tx(['Hidden', 'Скрыта']))))), over.map(k => /*#__PURE__*/React.createElement("div", {
      key: k,
      className: 'a2-fx-layer' + (at_(k) ? ' on' : '')
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      "data-part": k,
      className: "a2-fx-pick",
      "aria-current": at_(k),
      "aria-label": tx([`Set up: ${title(k)}`, `Настроить: ${title(k)}`]),
      onClick: () => show(k)
    }, /*#__PURE__*/React.createElement(Icon, {
      name: k
    }), /*#__PURE__*/React.createElement("span", null, /*#__PURE__*/React.createElement("small", null, tx(['Effect', 'Эффект']), at(k)), /*#__PURE__*/React.createElement("b", null, title(k)))), scenes.length > 1 && /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-fx-x",
      "aria-label": tx([`Remove: ${title(k)}`, `Убрать: ${title(k)}`]),
      onClick: () => toggle(k)
    }, "\xD7"))), over.length < MOST && /*#__PURE__*/React.createElement("button", {
      type: "button",
      "data-part": "add",
      className: buttonClass + (part === 'add' ? ' ring-2 ring-[var(--accent)]' : ''),
      disabled: !light,
      onClick: () => show('add')
    }, tx(['+ Add an effect', '+ Добавить эффект']))), over.length > 1 && has('trigger') && /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-3"
    }, tx(mixNote))), part === 'areas' ? /*#__PURE__*/React.createElement(window.AetherBoog75Areas, {
      areas: areas,
      lang: lang,
      buttonClass: buttonClass,
      cardClass: cardClass,
      painted: mask.on ? Object.keys(mask.keys).map(Number) : [],
      onDone: () => show(areasFrom.current)
    }) : part === 'paint' ? /*#__PURE__*/React.createElement("section", {
      className: cardClass + ' a2-fx-wide',
      "aria-label": tx(['Painting by hand', 'Раскраска вручную'])
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "mr-auto"
    }, tx(['Painted by hand', 'Раскраска вручную'])), /*#__PURE__*/React.createElement("span", {
      className: "text-sm"
    }, tx(['Show', 'Показывать'])), /*#__PURE__*/React.createElement(window.AetherBoog75Switch, {
      label: tx(['Show painted keys', 'Показывать раскраску']),
      checked: !!mask.on,
      disabled: !light,
      onChange: on => putMask({
        ...mask,
        on
      })
    })), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx(['These keys keep their colour over any base. The light of key presses is seen on top of them.', 'Эти клавиши держат свой цвет поверх любой основы. Свет от нажатий виден поверх них.'])), slider('gain', 'paint', gainOf('paint'), v => dim('paint', v, 150)), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-4 mb-2"
    }, tx(['Presets. Change single keys with the brush', 'Готовые раскраски. Отдельные клавиши можно поправить кистью'])), presets, /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": tx(['Groups of keys', 'Группы клавиш']),
      className: "flex flex-wrap items-center gap-2 mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "w-full"
    }, brush ? tx(['Paint at once', 'Покрасить сразу']) : tx(['Erase at once', 'Стереть сразу'])), sets.map(([n, has_]) => /*#__PURE__*/React.createElement("button", {
      key: n[0],
      type: "button",
      className: buttonClass,
      disabled: !light,
      onClick: () => paintKeys(window.AetherBoog75PreviewLayout.filter(k => has_(k.code)).map(k => Number(k.index)))
    }, tx(n)))), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2 mt-4 pt-3 border-t border-[var(--line)] text-sm"
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: !count,
      onClick: () => putMask({
        ...mask,
        keys: {}
      })
    }, tx(['Erase everything', 'Стереть всё'])))) : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "aria-label": tx(['Choice of effect', 'Выбор эффекта'])
    }, /*#__PURE__*/React.createElement("h2", null, part === 'base' ? tx(['Base', 'Основа']) : tx(['Effects', 'Эффекты'])), /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": tx(['Kinds of effects', 'Виды эффектов']),
      className: "a2-tabs a2-fx-shelf"
    }, rack.map(([id, label]) => /*#__PURE__*/React.createElement("button", {
      key: id,
      type: "button",
      "data-shelf": id,
      "aria-pressed": tab[0] === id,
      className: tab[0] === id ? 'on' : '',
      onClick: () => setShelf(id)
    }, tx(label)))), shelfNotes[tab[0]] && /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx(shelfNotes[tab[0]])), tab[0] !== 'presets' ? /*#__PURE__*/React.createElement("div", {
      className: "a2-fx-list mt-3"
    }, tab[2].map(k => k === 'none' ? /*#__PURE__*/React.createElement("button", {
      key: k,
      type: "button",
      "aria-pressed": !base,
      disabled: !light || !over.length,
      title: over.length ? undefined : tx(['Add an effect first', 'Сначала добавьте эффект']),
      className: 'a2-fx-item' + (!base && light ? ' on' : ''),
      onClick: () => base && toggle(base)
    }, /*#__PURE__*/React.createElement(Icon, {
      name: k
    }), /*#__PURE__*/React.createElement("span", null, tx(nothing))) : /*#__PURE__*/React.createElement("button", {
      key: k,
      type: "button",
      "aria-pressed": has(k) && !(covered && part === 'base'),
      title: tx(!has(k) && scenes.some(s => twins.includes(k) && twins.includes(s) && s !== k) ? sameColours : about[k] || byDepth[k]),
      disabled: !light || !has(k) && !allowed(k) || has(k) && scenes.length < 2 && !wholeBoard.includes(k),
      className: 'a2-fx-item' + (has(k) && !(covered && part === 'base') ? ' on' : ''),
      onClick: () => choose(k)
    }, /*#__PURE__*/React.createElement(Icon, {
      name: k
    }), /*#__PURE__*/React.createElement("span", null, title(k))))) : /*#__PURE__*/React.createElement("div", {
      className: "mt-3"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex items-center gap-2 mb-2"
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-[var(--text-dim)] mr-auto"
    }, tx(['Static colours, every key has its own', 'Готовые раскраски, без движения'])), past.length > 0 && /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-fx-reset",
      onClick: () => putMask(past[past.length - 1], true)
    }, tx(['Undo', 'Отменить']))), presets), part === 'base' && covered && /*#__PURE__*/React.createElement("p", {
      "data-testid": "light-covered",
      className: "text-xs opacity-75 mt-3"
    }, tx(['The painted keys cover the base now. Choose a base, and the painting is hidden.', 'Сейчас основу закрывают раскрашенные клавиши. Выберите основу, и раскраска скроется.'])), part !== 'base' && over.length >= MOST && /*#__PURE__*/React.createElement("p", {
      "data-testid": "light-full",
      className: "text-xs opacity-75 mt-3"
    }, tx(['Three effects at most. Remove one to add another.', 'Эффектов не больше трёх. Чтобы добавить другой, уберите один.']))), /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "aria-label": tx(['Parameters', 'Параметры'])
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex items-center gap-2"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "mr-auto"
    }, shown ? title(shown) : tx(['Parameters', 'Параметры'])), shown && /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "a2-fx-reset",
      disabled: pending || !changed,
      onClick: resetShown,
      title: tx(['Restore default colours and settings for this layer', 'Вернуть исходные цвета и настройки этого слоя'])
    }, tx(['Reset', 'Сбросить']))), tuned && /*#__PURE__*/React.createElement("div", {
      "data-testid": "light-giver",
      className: "a2-fx-note mt-3"
    }, tx([`Gives its colours to “${title(part)}”. It has the same settings when it is the base itself.`, `Отдаёт цвета эффекту «${title(part)}». Те же настройки у него и тогда, когда он сам стоит основой.`]), /*#__PURE__*/React.createElement("div", {
      className: "mt-2"
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      onClick: () => setTuning(false)
    }, tx([`Back to “${title(part)}”`, `Назад к «${title(part)}»`])))), about[shown] && /*#__PURE__*/React.createElement("p", {
      className: "text-xs mt-2"
    }, /*#__PURE__*/React.createElement("span", {
      className: "opacity-75"
    }, tx(about[shown])), shown === 'ambient' && /*#__PURE__*/React.createElement(React.Fragment, null, ' ', ask(title(shown), wordy.ambient))), shown === 'gradient' && !tuned && own && /*#__PURE__*/React.createElement("div", {
      "data-testid": "light-still",
      className: "a2-fx-note mt-3"
    }, tx([`“${title('gradient')}” always stands still. The same colours run in “${title('flow')}”.`, `«${title('gradient')}» всегда стоит на месте. Те же цвета бегут в «${title('flow')}».`]), /*#__PURE__*/React.createElement("div", {
      className: "mt-2"
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: pending,
      onClick: makeRun
    }, tx(['Make it run', 'Пусть бежит'])))), (shown === 'ambient' || given[shown] === 'ambient') && light.screen === 'none' && /*#__PURE__*/React.createElement("p", {
      "data-testid": "light-screen",
      className: "text-xs mt-2 text-amber-400"
    }, tx(['Windows does not give the picture of the screen now, so the keyboard shows nothing new. Aether keeps trying.', 'Windows сейчас не отдаёт картинку экрана, поэтому нового на клавиатуре нет. Aether пробует снова.'])), shown === 'ambient' && light.sleep > 0 && /*#__PURE__*/React.createElement("div", {
      "data-testid": "light-film",
      className: "a2-fx-note mt-3"
    }, tx(['During a film nobody presses a key, so the light goes out by itself.', 'Во время фильма клавиш никто не нажимает, и свет погаснет сам.']), /*#__PURE__*/React.createElement("div", {
      className: "mt-2"
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: pending,
      onClick: () => run('light_set', {
        sleep: 0
      })
    }, tx(['Never turn it off', 'Не гасить'])))), shown === 'ambient' && /*#__PURE__*/React.createElement("div", {
      "data-testid": "light-areas",
      className: "mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-fx-row"
    }, /*#__PURE__*/React.createElement("span", null, tx(['Screen areas', 'Области экрана'])), ask(tx(['Screen areas', 'Области экрана']), window.AetherBoog75AreasHelp), /*#__PURE__*/React.createElement("span", {
      className: "ml-auto flex"
    }, /*#__PURE__*/React.createElement(window.AetherBoog75Switch, {
      label: tx(['Use screen areas', 'Использовать области экрана']),
      checked: areas.all.on,
      disabled: !areas.all.list.length,
      onChange: on => areas.put({
        on
      })
    }))), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-1"
    }, tx(['Health, mana or skills of a game on keys of their own.', 'Здоровье, мана или умения игры на своих клавишах.'])), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass + ' mt-2',
      onClick: () => {
        areasFrom.current = part;
        show('areas');
      }
    }, areas.ready ? tx([`Set up areas: ${areas.ready} of 10`, `Настроить области: ${areas.ready} из 10`]) : tx(['Set up areas', 'Настроить области']))), shown && !tuned && slider('gain', shown, gainOf(shown), v => dim(shown, v, 150)), shown === 'orbit' && /*#__PURE__*/React.createElement("div", {
      "data-testid": "light-places",
      className: "mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("span", null, tx(['Circles around', 'Кружит вокруг']), ": ", places.length ? places.map(i => window.AetherBoog75Key.name(window.AetherBoog75PreviewLayout.find(k => Number(k.index) === i))).join(', ') : tx(['nothing', 'ничего'])), !places.length && /*#__PURE__*/React.createElement("p", {
      className: "text-xs mt-1 text-amber-400"
    }, tx(['No key is chosen, so “Orbit” is dark.', 'Ни одна клавиша не выбрана, поэтому «Орбита» не светится.'])), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("button", {
      type: "button",
      "aria-pressed": choosing,
      className: buttonClass + ' mt-2' + (choosing ? ' go' : ''),
      disabled: !light,
      onClick: () => {
        setChoosing(!choosing);
        if (!choosing) document.querySelector('.a2-page')?.scrollTo({
          top: 0,
          behavior: 'smooth'
        });
      }
    }, choosing ? tx(['Done', 'Готово']) : tx([`Choose keys: ${places.length} of ${PLACES}`, `Выбрать клавиши: ${places.length} из ${PLACES}`])))), 'hold' in ordinary && /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": tx(['Light of a press', 'Свет от нажатия']),
      className: "flex flex-wrap gap-2 mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "w-full a2-fx-row"
    }, tx(['Light of a press', 'Свет от нажатия']), ask(tx(['Light of a press', 'Свет от нажатия']), wordy.hold)), lasting.map(([v, n]) => /*#__PURE__*/React.createElement("button", {
      key: String(v),
      type: "button",
      "aria-pressed": !!values.hold === v,
      className: mark(!!values.hold === v),
      onClick: () => tune(shown, {
        hold: v
      })
    }, tx(n)))), fields.includes(shown) && own && /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": tx([`Colour: ${title(shown)}`, `Цвет: ${title(shown)}`]),
      className: "mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "a2-fx-row"
    }, tx(['Colours', 'Цвета']), ask(tx(['Colours', 'Цвета']), wordy.looks)), /*#__PURE__*/React.createElement("div", {
      className: "a2-looks mt-2"
    }, looks.map(([n, text], i) => /*#__PURE__*/React.createElement("button", {
      key: i,
      type: "button",
      "aria-pressed": !colouring.own && values.look === i,
      className: !colouring.own && values.look === i ? 'on' : '',
      onClick: () => {
        if (colouring.own) paint(shown, false, colouring.colours);
        if (values.look !== i) tune(shown, {
          look: i
        });
      }
    }, /*#__PURE__*/React.createElement("i", {
      style: {
        background: stripe(text)
      }
    }), tx(n))), /*#__PURE__*/React.createElement("button", {
      type: "button",
      "aria-pressed": colouring.own,
      className: colouring.own ? 'on' : '',
      onClick: () => paint(shown, true, colouring.colours)
    }, /*#__PURE__*/React.createElement("i", {
      style: {
        background: `linear-gradient(90deg,${colouring.colours.join(',')})`
      }
    }), tx(['My two colours', 'Свои два цвета']))), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3 mt-2"
    }, colouring.colours.map((c, i) => /*#__PURE__*/React.createElement("label", {
      key: i,
      className: "flex items-center gap-2"
    }, tx(flow[i]), /*#__PURE__*/React.createElement("input", {
      "aria-label": tx(flow[i]),
      type: "color",
      value: c,
      onChange: e => paint(shown, true, colouring.colours.map((v, j) => j === i ? e.target.value : v), 150),
      className: "h-9 w-14 rounded"
    }))))), 'way' in ordinary && /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": tx(['Direction', 'Направление']),
      className: "flex flex-wrap gap-2 mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "w-full"
    }, tx(['Direction', 'Направление'])), ways.map(([sign, n], i) => /*#__PURE__*/React.createElement("button", {
      key: i,
      type: "button",
      "aria-label": tx(n),
      title: tx(n),
      "aria-pressed": values.way === i,
      className: mark(values.way === i),
      onClick: () => tune(shown, {
        way: i
      })
    }, sign))), 'clockwise' in ordinary && /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": tx(['Direction', 'Направление']),
      className: "flex flex-wrap gap-2 mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "w-full"
    }, tx(['Direction', 'Направление'])), [[true, ['Clockwise', 'По часовой']], [false, ['Anticlockwise', 'Против часовой']]].map(([v, n]) => /*#__PURE__*/React.createElement("button", {
      key: String(v),
      type: "button",
      "aria-pressed": values.clockwise === v,
      className: mark(values.clockwise === v),
      onClick: () => tune(shown, {
        clockwise: v
      })
    }, tx(n))), 'wound' in ordinary && /*#__PURE__*/React.createElement("label", {
      className: "flex items-center gap-2 w-full"
    }, /*#__PURE__*/React.createElement("input", {
      "data-testid": "light-wound",
      type: "checkbox",
      checked: !values.wound,
      onChange: e => tune(shown, {
        wound: !e.target.checked
      })
    }), tx(['Wind the arms the other way', 'Закрутить рукава в другую сторону']))), 'shape' in ordinary && /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": tx(['Shape', 'Форма']),
      className: "flex flex-wrap gap-2 mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "w-full"
    }, tx(['Shape', 'Форма'])), shapes.map((n, i) => /*#__PURE__*/React.createElement("button", {
      key: i,
      type: "button",
      "aria-pressed": values.shape === i,
      className: mark(values.shape === i),
      onClick: () => tune(shown, {
        shape: i
      })
    }, tx(n)))), 'inwards' in ordinary && /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": tx(['Direction', 'Направление']),
      className: "flex flex-wrap gap-2 mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "w-full"
    }, tx(['Direction', 'Направление'])), [[false, ['From the middle', 'От середины']], [true, ['To the middle', 'К середине']]].map(([v, n]) => /*#__PURE__*/React.createElement("button", {
      key: String(v),
      type: "button",
      "aria-pressed": values.inwards === v,
      className: mark(values.inwards === v),
      onClick: () => tune(shown, {
        inwards: v
      })
    }, tx(n)))), own && !fields.includes(shown) && (() => {
      const {
          own: mine,
          colours
        } = colouring,
        random_ = !!values.random,
        labels = colours.length < 2 ? single : pairs[shown] || flow,
        canBase = basable.includes(shown),
        lent = canBase && based.list.includes(shown),
        free = () => {
          if (lent) lend({
            list: based.list.filter(k => k !== shown)
          });
        },
        plain = usual[shown] === running ? wordy.running : 'random' in ordinary || usual[shown] === random ? wordy.random : wordy.colour,
        pick = (on, rnd) => {
          free();
          if ('random' in ordinary && random_ !== rnd) tune(shown, {
            random: rnd
          });
          if (!rnd) paint(shown, on, colours);
        };
      return /*#__PURE__*/React.createElement("div", {
        role: "group",
        "aria-label": tx([`Colour: ${title(shown)}`, `Цвет: ${title(shown)}`]),
        className: "flex flex-wrap items-center gap-2 mt-4 text-sm"
      }, /*#__PURE__*/React.createElement("span", {
        className: "w-full a2-fx-row"
      }, tx(['Colour', 'Цвет']), ask(tx(['Colour', 'Цвет']), canBase ? plain.map((t, i) => t + '\n\n' + wordy.based[i]) : plain)), !(own.fixed && !('random' in ordinary) && !canBase) && /*#__PURE__*/React.createElement(React.Fragment, null, !own.fixed && /*#__PURE__*/React.createElement("button", {
        "aria-pressed": !mine && !random_ && !lent,
        className: mark(!mine && !random_ && !lent),
        onClick: () => pick(false, false)
      }, tx(usual[shown] || ['Usual', 'Обычный'])), 'random' in ordinary && /*#__PURE__*/React.createElement("button", {
        "aria-pressed": random_ && !lent,
        className: mark(random_ && !lent),
        onClick: () => pick(mine, true)
      }, tx(random)), canBase && /*#__PURE__*/React.createElement("button", {
        "aria-pressed": lent,
        className: mark(lent),
        onClick: () => {
          if (!lent) lend({
            list: [...based.list, shown],
            donors: nowOn || based.donors[shown] ? based.donors : {
              ...based.donors,
              [shown]: FIRST_GIVER
            }
          });
        }
      }, tx(['From the base', 'Из основы'])), /*#__PURE__*/React.createElement("button", {
        "aria-pressed": mine && !random_ && !lent,
        className: mark(mine && !random_ && !lent),
        onClick: () => pick(true, false)
      }, tx(['My own', 'Свой']))), colours.map((c, i) => /*#__PURE__*/React.createElement("label", {
        key: i,
        className: "flex items-center gap-2"
      }, colours.length > 1 && tx(labels[i]), /*#__PURE__*/React.createElement("input", {
        "aria-label": tx(labels[i]),
        type: "color",
        value: c,
        onChange: e => {
          free();
          if (random_) tune(shown, {
            random: false
          });
          paint(shown, true, colours.map((v, j) => j === i ? e.target.value : v), 150);
        },
        className: "h-9 w-14 rounded"
      }))), lent && /*#__PURE__*/React.createElement("label", {
        className: "w-full flex flex-wrap items-center gap-2"
      }, tx(['Take colours from', 'Брать цвета у основы']), /*#__PURE__*/React.createElement("select", {
        "data-testid": "light-donor",
        className: "p-2",
        value: giver,
        onChange: e => {
          const {
            [shown]: _,
            ...rest
          } = based.donors;
          lend({
            donors: e.target.value ? {
              ...rest,
              [shown]: e.target.value
            } : rest
          });
        }
      }, /*#__PURE__*/React.createElement("option", {
        value: ""
      }, tx(['The one that is on', 'Та, что сейчас включена']), ": ", covered ? tx(['painted by hand', 'раскраска вручную']) : base ? title(base) : tx(['none', 'никакой'])), shelves.base.filter(([id]) => id !== 'presets').map(([id, label, list]) => /*#__PURE__*/React.createElement("optgroup", {
        key: id,
        label: tx(label)
      }, list.filter(k => k !== 'none').map(k => /*#__PURE__*/React.createElement("option", {
        key: k,
        value: k
      }, title(k))))))), lent && giver && /*#__PURE__*/React.createElement("button", {
        type: "button",
        className: buttonClass,
        onClick: () => giver === base ? show('base') : setTuning(true)
      }, tx([`Settings of “${title(giver)}”`, `Настройки основы «${title(giver)}»`])), lent && giver && giver !== base && !values.inverted && /*#__PURE__*/React.createElement("p", {
        "data-testid": "light-giver-note",
        className: "w-full text-xs opacity-75"
      }, tx([`Only “${title(shown)}” takes the colours of “${title(giver)}”.`, `Цвета основы «${title(giver)}» берёт только «${title(shown)}».`]), base && !covered && tx([` The keyboard itself goes on with “${title(base)}”.`, ` На самой клавиатуре остаётся основа «${title(base)}».`])), lent && !giver && !nowOn && !values.inverted && /*#__PURE__*/React.createElement("p", {
        "data-testid": "light-no-base",
        className: "w-full text-xs text-amber-400"
      }, tx(['No base is on now, so the light keeps its other colours. Choose a base for it here.', 'Основа выключена. Эффект использует собственные цвета. Здесь можно выбрать другую основу.'])), lent && !!values.inverted && /*#__PURE__*/React.createElement("p", {
        "data-testid": "light-no-lend",
        className: "w-full text-xs text-amber-400"
      }, tx(['An inverted effect does not take the colours of the base: turn off “Inverted”.', 'Перевёрнутый эффект цвета основы не берёт: снимите галочку «Наоборот».'])));
    })(), part === 'base' && taken.length > 0 && /*#__PURE__*/React.createElement("p", {
      "data-testid": "light-lent",
      className: "text-sm mt-4"
    }, tx([`The base is dim, its colours go to: ${taken.map(title).join(', ')}.`, `Основа притушена, её цвета берут: ${taken.map(title).join(', ')}.`])), (sharing || part === 'base' && taken.length > 0) && slider('rest', shown || 'base', based.rest, v => lend({
      rest: v
    }, 150)), 'vertical' in ordinary && /*#__PURE__*/React.createElement("div", {
      role: "group",
      "aria-label": tx(['Direction', 'Направление']),
      className: "flex flex-wrap gap-2 mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("span", {
      className: "w-full"
    }, tx(['Direction', 'Направление'])), [[false, ['Sideways', 'По горизонтали']], [true, ['Up and down', 'По вертикали']]].map(([v, s]) => /*#__PURE__*/React.createElement("button", {
      key: String(v),
      type: "button",
      "aria-pressed": values.vertical === v,
      className: mark(values.vertical === v),
      onClick: () => tune(shown, {
        vertical: v
      })
    }, tx(s)))), onDark.includes(shown) && base && !covered && gainOf(base) > 40 && /*#__PURE__*/React.createElement("div", {
      "data-testid": "light-dark",
      className: "a2-fx-note mt-3"
    }, tx([`Seen best on a dark keyboard. Now “${title(base)}” shines below it.`, `Лучше всего виден на тёмной клавиатуре. Сейчас под ним светит «${title(base)}».`]), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-2 mt-2"
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      onClick: () => dim(base, DIM)
    }, tx([`Dim the base to ${DIM}%`, `Основу на ${DIM} %`])), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: pending,
      onClick: () => toggle(base)
    }, tx(['Remove the base', 'Убрать основу'])))), knobsShown.map(k => slider(k, shown, values[k], v => tune(shown, {
      [k]: v
    }, 150))), 'inverted' in ordinary && /*#__PURE__*/React.createElement("label", {
      className: "flex items-center gap-2 mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("input", {
      "data-testid": "light-inverted",
      type: "checkbox",
      checked: !!values.inverted,
      disabled: !light,
      onChange: e => tune(shown, {
        inverted: e.target.checked
      })
    }), tx(['Inverted: the board shines, a press darkens it', 'Наоборот: всё светится, нажатие гасит'])), 'base' in ordinary && !lowest && !values.inverted && !sharing && /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-3"
    }, tx(['At rest the layer below is seen.', 'В покое виден слой, который лежит ниже.'])), light?.rainbow && shown !== 'ambient' && /*#__PURE__*/React.createElement("div", {
      className: "mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-fx-row"
    }, /*#__PURE__*/React.createElement("span", null, tx(['Rainbow speed', 'Скорость радуги'])), ask(tx(['Rainbow speed', 'Скорость радуги']), wordy.rainbow), /*#__PURE__*/React.createElement("span", {
      "data-testid": "light-turn",
      className: "font-mono"
    }, tx([`${light.turn} s/turn`, `круг ${String(light.turn).replace('.', ',')} с`]))), /*#__PURE__*/React.createElement("input", {
      "aria-label": tx(['Rainbow speed', 'Скорость радуги']),
      type: "range",
      min: "1",
      max: "6",
      step: "1",
      value: speed ?? light.speed,
      onChange: e => {
        const v = Number(e.target.value);
        setSpeed(v);
        run('light_set', {
          speed: v
        });
      },
      className: "w-full mt-1 accent-[var(--accent)]"
    })), light?.paced && /*#__PURE__*/React.createElement("div", {
      className: "mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-fx-row"
    }, /*#__PURE__*/React.createElement("span", null, tx(['Speed of stock effects', 'Скорость штатных эффектов'])), ask(tx(['Speed of stock effects', 'Скорость штатных эффектов']), wordy.pace), /*#__PURE__*/React.createElement("span", {
      "data-testid": "light-pace",
      className: "font-mono"
    }, stockSpeed ?? light.pace, "/4")), /*#__PURE__*/React.createElement("input", {
      "aria-label": tx(['Speed of stock effects', 'Скорость штатных эффектов']),
      type: "range",
      min: "1",
      max: "4",
      step: "1",
      value: stockSpeed ?? light.pace,
      onChange: e => {
        const v = Number(e.target.value);
        setStockSpeed(v);
        run('light_set', {
          pace: v
        });
      },
      className: "w-full mt-1 accent-[var(--accent)]"
    })), light?.reactive && /*#__PURE__*/React.createElement("p", {
      "data-testid": "light-keys",
      className: 'text-xs mt-2 ' + (light.keys ? 'opacity-75' : 'text-amber-400')
    }, tx(light.keys ? several ? seesKeys : ['Without key presses the board is dark, or dim with “Light under fingers”. While such an effect is on, Aether sees which key of this keyboard is pressed. It is not sent anywhere and not saved, except lonely presses: they are on the “Key test” screen.', 'Пока ничего не нажато, клавиатура тёмная, а в «Свет под пальцами» приглушённая. Пока включён такой эффект, Aether видит, какая клавиша этой клавиатуры нажата. Это не отправляется и никуда не записывается, кроме одиноких нажатий: они видны на экране «Проверка клавиш».'] : ['Windows does not report key presses to Aether, so this effect stays still. Turn the effects off and on again.', 'Windows не сообщает Aether о нажатиях, поэтому эффект не реагирует. Выключите эффекты и включите снова.'])), has('trigger') && !light.reactive && !light.keys && /*#__PURE__*/React.createElement("p", {
      "data-testid": "light-trigger",
      className: "text-xs mt-2 text-amber-400"
    }, tx(['Windows does not report key presses to Aether, so “Rapid Trigger” stays dark. Turn the effects off and on again.', 'Windows не сообщает Aether о нажатиях, поэтому «Rapid Trigger» не светится. Выключите эффекты и включите снова.'])), (byDepth[shown] || any(byDepth) && !light.depth) && /*#__PURE__*/React.createElement("p", {
      "data-testid": "light-depth",
      className: 'text-xs mt-2 ' + (light.depth ? 'opacity-75' : 'text-amber-400')
    }, tx(light.depth ? (byDepthOwn[shown] && own.own ? byDepthOwn : byDepth)[shown].map((s, i) => s + ' ' + depthNote[i]) : ['The keyboard does not report key depth, so the light only follows ordinary presses. Choose the effect again to retry.', 'Клавиатура не сообщает глубину, поэтому свет отвечает только на обычные нажатия. Чтобы попробовать снова, выберите эффект ещё раз.'])), light && !shown && /*#__PURE__*/React.createElement("p", {
      className: "text-sm opacity-75 mt-3"
    }, part === 'base' ? tx(['Without a base only the effects and the painted keys shine.', 'Без основы светятся только эффекты и раскрашенные клавиши.']) : tx(['Choose an effect from the list.', 'Выберите эффект из списка.'])))))), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("label", {
      className: "flex items-center gap-3 text-sm"
    }, tx(['Turn the light off when idle', 'Гасить свет при бездействии']), /*#__PURE__*/React.createElement("select", {
      "data-testid": "light-sleep",
      className: "p-2",
      value: light?.sleep ?? 0,
      disabled: !light,
      onChange: e => run('light_set', {
        sleep: Number(e.target.value)
      })
    }, [0, .25, 1, 3, 5, 10, 30].map(m => /*#__PURE__*/React.createElement("option", {
      key: m,
      value: m
    }, m === .25 ? tx(['16 s', '16 с']) : m ? `${m} ${tx(['min', 'мин'])}` : tx(['Never', 'Никогда']))))), light?.sleep > 0 && /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx(['Counts from the last key press on this keyboard or the last change of the light in this window. The mouse does not matter.', 'Отсчёт идёт от последнего нажатия на этой клавиатуре или от последней правки света в этом окне. Мышь не учитывается.'])), capsNow && /*#__PURE__*/React.createElement("div", {
      "data-testid": "light-caps",
      className: "mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3"
    }, /*#__PURE__*/React.createElement(window.AetherBoog75Switch, {
      label: tx(['Show Caps Lock on its key', 'Показывать Caps Lock на его клавише']),
      checked: capsNow.on,
      onChange: on => showCaps({
        on
      })
    }), /*#__PURE__*/React.createElement("span", null, tx(['Show Caps Lock on its key', 'Показывать Caps Lock на его клавише'])), /*#__PURE__*/React.createElement("input", {
      type: "color",
      "aria-label": tx(['Colour of Caps Lock', 'Цвет Caps Lock']),
      value: capsNow.colour,
      disabled: !capsNow.on,
      onChange: e => showCaps({
        colour: e.target.value
      }, 150),
      className: "h-9 w-14 rounded"
    })), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx(['While Caps Lock is on, its key shines in this colour over any effect. It needs the light of Aether to be on. The sign at the top of the window works always.', 'Пока Caps Lock включён, его клавиша светится этим цветом поверх любого эффекта. Для этого свет Aether должен быть включён. Значок наверху окна работает всегда.']))), !fnDim && fnLine, /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx(['The PC draws the effect and sends it to the keyboard. It keeps running from the tray.', 'Эффект рисует ПК и передаёт на клавиатуру. Он продолжает работать, когда программа в трее.'])))));
  }
  // Work from the tray and the start with Windows. The switch belongs to the light, so it is read from its status.
  function Boog75Background({
    buttonClass,
    cardClass,
    lang
  }) {
    const tx = p => p[lang === 'ru' ? 1 : 0];
    const [light, setLight] = useState(null),
      [pending, setPending] = useState(false),
      [error, setError] = useState('');
    const alive = useRef(true),
      turn = useRef(0),
      able = typeof window.pywebview?.api?.light_status === 'function';
    const run = async (fn, ...args) => {
      turn.current++;
      setPending(true);
      try {
        const r = await window.pywebview.api[fn](...args);
        if (!alive.current) return;
        if (r?.ok) {
          setLight(r.light);
          setError('');
        } else setError(r?.error || '—');
      } catch (e) {
        if (alive.current) setError(String(e.message || e));
      } finally {
        if (alive.current) setPending(false);
      }
    };
    // The same switch is in the menu of the tray icon, so the window looks at it all the time.
    useEffect(() => {
      alive.current = true;
      if (!able) return;
      let timer = 0;
      run('light_status', lang);
      const look = async () => {
        const id = turn.current;
        if (!document.hidden) try {
          const r = await window.pywebview.api.light_status(lang);
          if (alive.current && id === turn.current && r?.ok) setLight(r.light);
        } catch (e) {}
        if (alive.current) timer = setTimeout(look, 1000);
      };
      timer = setTimeout(look, 1000);
      return () => {
        alive.current = false;
        clearTimeout(timer);
      };
    }, []);
    if (!able) return null;
    return /*#__PURE__*/React.createElement(React.Fragment, null, error && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "text-sm text-red-400"
    }, error), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-xl"
    }, tx(['Background', 'Работа в фоне'])), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2"
    }, tx(['Closing the window sends Aether to the tray. To quit completely, use Exit in the tray icon menu: the light of the keyboard itself comes back, plain white with firmware R125 and newer.', 'Крестик сворачивает Aether в трей. Полностью закрыть программу можно через «Выход» в меню значка. Тогда вернётся свет самой клавиатуры, с прошивкой R125 и новее это ровный белый.'])), light?.autostart?.supported && /*#__PURE__*/React.createElement("label", {
      className: "flex items-center gap-2 mt-3 text-sm"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: !!light.autostart.enabled,
      disabled: pending,
      onChange: e => run('light_autostart', e.target.checked)
    }), tx(['Start with Windows, straight to the tray', 'Запускать вместе с Windows, сразу в трее'])), light?.autostart?.supported && /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)] mt-1"
    }, tx(['The same switch is in the menu of the tray icon: right click on it.', 'Тот же выключатель есть в меню значка в трее, по правой кнопке мыши.'])), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-3"
    }, tx(['Requires firmware R104 or newer. Close other configurators. Effects never change stored settings or firmware.', 'Нужна прошивка R104 или новее. Закройте другие конфигураторы. Эффекты не меняют сохранённые настройки и прошивку.']))));
  }
  Object.assign(window, {
    AetherBoog75Light: Boog75Light,
    AetherBoog75UseLive: useLive,
    AetherBoog75ScreenColour: screenColour
  });
  window.AetherBoog75Background = Boog75Background;
})();