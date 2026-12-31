(() => {
  const {
    useState,
    useEffect,
    useRef,
    useMemo
  } = React;
  const {
    IFolder,
    IKeyboard,
    IBulb,
    IGauge,
    ICrosshair,
    IGrid,
    IPlug,
    IPower,
    IChevron,
    IChevronD,
    ICheck,
    IEdit,
    IRefresh,
    IZap,
    ISave,
    ILink,
    IUnlink,
    IPalette,
    IActivity,
    IWaves,
    ISettings,
    ITrash,
    IPlus,
    ICpu,
    ILayers,
    IMore,
    IDownload
  } = window.AetherIcons;
  const {
    KeyboardPanel
  } = window.AetherKeyboard;
  const {
    KeymapSection,
    ActuationSection,
    LightingSection,
    SOCDSection,
    GamepadSection,
    OtherSection,
    ActuationToolbar
  } = window.AetherSections;
  const {
    ThemePopup,
    useTheme
  } = window.AetherTheme;

  // Desktop-widget shell (foundation) + section widget registries.
  const {
    Workspace,
    TopBar: DesktopTopBar,
    SECTION_DEFS
  } = window.AetherDesktop;
  const SetupWizard = window.AetherWizard && window.AetherWizard.SetupWizard;
  const BoardSubmit = window.AetherBoardSubmit && window.AetherBoardSubmit.BoardSubmit;

  // Board awareness (PER_BOARD_PARITY_PLAN.md step 4) — all guarded so a missing
  // component file degrades to exactly the previous single-board UI.
  const AetherBoard = window.AetherBoard || {};
  const BoardContext = AetherBoard.BoardContext;
  const makeBoardContextValue = AetherBoard.makeBoardContextValue;
  const BoardPicker = window.AetherBoardPicker && window.AetherBoardPicker.BoardPicker;
  const UnsupportedNotices = window.AetherNotices && window.AetherNotices.UnsupportedNotices;

  // Placeholder for sections not yet built by later waves — a single
  // "coming soon" widget so the workspace surface isn't blank.
  const comingSoon = label => [{
    id: "soon",
    title: label,
    default: {
      x: 60,
      y: 48,
      w: 420,
      h: 220
    },
    min: {
      w: 300,
      h: 160
    },
    render: () => /*#__PURE__*/React.createElement("div", {
      className: "grid place-items-center h-full text-center px-6"
    }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("div", {
      className: "font-title text-[22px] text-[var(--text)] mb-1"
    }, label), /*#__PURE__*/React.createElement("div", {
      className: "font-mono text-[11px] uppercase tracking-[0.22em] text-[var(--text-faint)]"
    }, "workspace coming soon")))
  }];

  // Registry: section id → widget array, sourced from each workspace file's
  // window.AetherWorkspaces.<SECTION>_WIDGETS export; falls back to a placeholder
  // if a workspace file failed to load.
  const wsArr = (key, label) => {
    const a = window.AetherWorkspaces && window.AetherWorkspaces[key] || [];
    return a.length ? a : comingSoon(label);
  };
  // The Dashboard (roadmap Phase 5) is ONE composed page, not a widget
  // desktop: workspaces/dashboard.jsx exports a component as DASHBOARD_PAGE.
  // If that file failed to load, the "coming soon" placeholder shows instead.
  const DashboardPage = window.AetherWorkspaces && window.AetherWorkspaces.DASHBOARD_PAGE;
  const WIDGETS = {
    dashboard: comingSoon("Dashboard"),
    actuation: wsArr("ACTUATION_WIDGETS", "Actuation"),
    keymap: wsArr("KEYMAP_WIDGETS", "Keymap"),
    macros: wsArr("MACROS_WIDGETS", "Macros"),
    analytics: wsArr("ANALYTICS_WIDGETS", "Analytics"),
    lighting: wsArr("LIGHTING_WIDGETS", "Lighting"),
    socd: wsArr("SOCD_WIDGETS", "SOCD"),
    gamepad: wsArr("GAMEPAD_WIDGETS", "Gamepad"),
    settings: wsArr("SETTINGS_WIDGETS", "Settings")
  };

  // Sections that exist only when the active board declares the capability
  // (registry flag === true). With NO board data at all (bridge down, plain
  // browser) the gate fails open like every other capability gate; a "wip"
  // (source-only) or false flag hides the tab, so other boards never see a
  // Macros section they cannot drive. Analytics needs the host-side key
  // statistics (keyStats: a board with a live travel stream).
  const SECTION_CAPS = {
    macros: "macros",
    analytics: "keyStats"
  };
  const sectionAllowed = (id, board) => {
    const cap = SECTION_CAPS[id];
    if (!cap) return true;
    const caps = board && board.capabilities;
    if (!caps || typeof caps !== "object") return true; // fail-open on unknown
    return caps[cap] === true;
  };

  /* ============================================================
     HID bridge — talks to the native Python Api (window.pywebview.api).
     Every control calls these with real, structured values; there is NO
     DOM/CSS scraping. Safely no-ops when run outside the webview.
     ============================================================ */
  const getApi = () => window.pywebview && window.pywebview.api || null;

  // Honest-failure tap: when the backend refuses an operation with
  // {ok:false, unsupported:true, feature, error} (per-board capability gating),
  // broadcast it so the App can surface the reason instead of the call failing
  // silently. Results pass through UNCHANGED, so every existing caller behaves
  // exactly as before — and on a fully-supported board (Aula Win60 HE) the
  // backend never returns `unsupported`, so this never fires there.
  const unsupportedListeners = new Set();
  const emitUnsupported = (name, res) => {
    unsupportedListeners.forEach(fn => {
      try {
        fn(name, res);
      } catch {}
    });
  };
  const tapUnsupported = name => r => {
    if (r && r.ok === false && r.unsupported) emitUnsupported(name, r);
    return r;
  };
  const apiCall = (name, ...args) => {
    const api = getApi();
    if (!api || typeof api[name] !== "function") return Promise.resolve({
      ok: false,
      error: "no bridge"
    });
    try {
      return Promise.resolve(api[name](...args)).then(tapUnsupported(name));
    } catch (e) {
      return Promise.resolve({
        ok: false,
        error: String(e)
      });
    }
  };
  // Run bridge calls ONE AFTER ANOTHER. pywebview executes every js_api call on
  // a fresh Python thread, so `apiCall(a); apiCall(b);` gives no ordering
  // guarantee between a and b — use this wherever order matters (e.g. stop the
  // host effect engine, THEN write a firmware mode). Resolves to the last result.
  const callSeq = calls => calls.reduce((p, c) => p.then(() => apiCall(...c)), Promise.resolve());
  const hexToRgbArr = hex => {
    const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || "");
    return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : [0, 0, 0];
  };
  // Non-array input (a malformed bridge reply) renders black instead of throwing:
  // an exception here unmounted the whole app.
  const rgbToHex = rgb => "#" + (Array.isArray(rgb) ? rgb : [0, 0, 0]).map(c => Math.max(0, Math.min(255, c | 0)).toString(16).padStart(2, "0")).join("");
  // Lighting %→firmware steps. `max` comes from the active board's registry
  // (lighting.brightnessMax/speedMax); the default 4 is the Win60 scale and
  // makes these exactly the legacy functions (0% = off). Boards with a
  // different scale (MINI 60 HE PRO: 0..5) pass their own max.
  const briByte = (pct, max = 4) => pct <= 0 ? 0 : Math.max(1, Math.min(max, Math.ceil(pct / 100 * max)));
  const spdByte = (pct, max = 4) => Math.max(1, Math.min(max, Math.round(pct / 100 * (max - 1)) + 1));
  // Firmware light modes (decoded from the official driver: cmd 7, byte5=mode,
  // refreshColorView() defines each mode's controls). Each entry: the firmware
  // mode byte, whether it uses a background color (2-color), a speed control, what
  // kind of direction control it exposes, and whether Full-RGB applies.
  // dir: "none" | "lr" (left/right) | "ud" (up/down) | "all" (4-way+gather/spread)
  //      | "rotate" (CW/CCW) | "gather" (gather/spread).  custom (10) = per-key.
  const FW_MODES = {
    static: {
      byte: 0,
      bg: false,
      speed: false,
      dir: "none",
      full: false
    },
    breath: {
      byte: 1,
      bg: true,
      speed: true,
      dir: "none",
      full: true
    },
    wave: {
      byte: 2,
      bg: true,
      speed: true,
      dir: "all",
      full: true
    },
    neon: {
      byte: 3,
      bg: true,
      speed: true,
      dir: "none",
      full: true
    },
    radar: {
      byte: 4,
      bg: true,
      speed: true,
      dir: "rotate",
      full: true
    },
    reactive: {
      byte: 6,
      bg: true,
      speed: true,
      dir: "none",
      full: true
    },
    // VENDOR-CORRECTED (hed.aulacn.com config__language.json, lightMode<N>, and
    // the board's own readLightList): byte 7 = Aurora (gather/spread), byte 11 =
    // Cross (no direction), byte 16 = Fireworks. The old table had those three
    // swapped, so e.g. picking "Fireworks" made the firmware render Cross.
    aurora: {
      byte: 7,
      bg: true,
      speed: true,
      dir: "gather",
      full: true
    },
    ripple: {
      byte: 8,
      bg: true,
      speed: true,
      dir: "none",
      full: true
    },
    twinkle: {
      byte: 9,
      bg: true,
      speed: true,
      dir: "none",
      full: true
    },
    custom: {
      byte: 10,
      bg: false,
      speed: false,
      dir: "none",
      full: false
    },
    cross: {
      byte: 11,
      bg: true,
      speed: true,
      dir: "none",
      full: true
    },
    frenzy: {
      byte: 16,
      bg: true,
      speed: true,
      dir: "none",
      full: true
    },
    speedres: {
      byte: 12,
      bg: true,
      speed: false,
      dir: "ud",
      full: true
    },
    autorip: {
      byte: 14,
      bg: true,
      speed: true,
      dir: "none",
      full: true
    },
    striation: {
      byte: 15,
      bg: true,
      speed: true,
      dir: "lr",
      full: true
    },
    fireworks: {
      byte: 16,
      bg: true,
      speed: true,
      dir: "none",
      full: true
    }
  };
  const MODE_BYTE = Object.fromEntries(Object.entries(FW_MODES).map(([k, v]) => [k, v.byte]));
  // SOCD key labels (BASIC/EXTENDED) → design data-code, from the keyboard layout.
  const LABEL_TO_CODE = (() => {
    const map = {};
    // ALL_ROWS: every board layout's keys, so 68-key labels (Del, ↑ ...) resolve too.
    const KBm = window.AetherKeyboard || {};
    (KBm.ALL_ROWS || KBm.KB_ROWS || []).flat().forEach(([label, _u, code]) => {
      if (label && code && !(label in map)) map[label] = code;
    });
    return map;
  })();

  // SOCD tab rows ({k1, k2, mode} with key LABELS) -> set_socd pairs (design
  // codes). Rows missing a key are skipped; [] clears the board's pairs. A later
  // row over the SAME two keys (either order) is dropped: the firmware only
  // honours the first pair for a key pair (A=D M2 + D=A M2 acted as A=D M2).
  // `mode` is the vendor's model NUMBER (1..4) and is what the bridge takes:
  // each board's driver turns it into its own wire byte (the Win60 subtracts
  // one, the others send it as is). See components/socd-model.jsx.
  const {
    SOCD_REV,
    modelOf: socdModelOf,
    migrateState: migrateSocdState
  } = window.AetherSocd;
  const socdPairsFrom = rows => {
    const seen = new Set();
    return (rows || []).filter(p => p && p.k1 && p.k2).map(p => ({
      model: socdModelOf(p.mode),
      key1: LABEL_TO_CODE[p.k1] || p.k1,
      key2: LABEL_TO_CODE[p.k2] || p.k2
    })).filter(p => {
      const k = [p.key1, p.key2].sort().join("+");
      if (seen.has(k)) return false;
      seen.add(k);
      return true;
    });
  };

  // A saved profile's board-side settings for Api.apply_profile_to_board (game
  // auto-switch). A field the profile never stored is null, so the board keeps
  // what it has instead of receiving a default.
  const profileBoardSpec = st => {
    const s = st || {};
    const num = v => typeof v === "number" && isFinite(v) ? v : null;
    return {
      actuation: num(s.actuation),
      rtEnabled: !!s.rtEnabled,
      rtPress: num(s.rtPress) ?? 0.05,
      rtRelease: num(s.rtRelease) ?? 0.05,
      socd: Array.isArray(s.socdProfiles) ? socdPairsFrom(migrateSocdState(s).socdProfiles) : null
    };
  };

  // Keymap target label → USB HID usage code (page 0x07). Used by Remap Key.
  const HID_BY_LABEL = (() => {
    const m = {};
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("").forEach((c, i) => {
      m[c] = 0x04 + i;
    });
    // number row (label forms used by BASIC_KEYS): 1..9 then 0
    [["1!", 0x1e], ["2@", 0x1f], ["3#", 0x20], ["$4", 0x21], ["5%", 0x22], ["6^", 0x23], ["7&", 0x24], ["8*", 0x25], ["9(", 0x26], ["0)", 0x27]].forEach(([k, v]) => {
      m[k] = v;
    });
    Object.assign(m, {
      "Enter": 0x28,
      "Esc": 0x29,
      "Back": 0x2a,
      "Tab": 0x2b,
      "Space": 0x2c,
      "-_": 0x2d,
      "=+": 0x2e,
      "{[": 0x2f,
      "}]": 0x30,
      "\\|": 0x31,
      ";:": 0x33,
      "'\"": 0x34,
      "`~": 0x35,
      ",<": 0x36,
      ".>": 0x37,
      "/?": 0x38,
      "Caps": 0x39,
      "F1": 0x3a,
      "F2": 0x3b,
      "F3": 0x3c,
      "F4": 0x3d,
      "F5": 0x3e,
      "F6": 0x3f,
      "F7": 0x40,
      "F8": 0x41,
      "F9": 0x42,
      "F10": 0x43,
      "F11": 0x44,
      "F12": 0x45,
      "PrtSc": 0x46,
      "ScrLk": 0x47,
      "Pause": 0x48,
      "Ins": 0x49,
      "Home": 0x4a,
      "PgUp": 0x4b,
      "Del": 0x4c,
      "End": 0x4d,
      "PgDn": 0x4e,
      "Right": 0x4f,
      "Left": 0x50,
      "Down": 0x51,
      "Up": 0x52,
      "Menu": 0x65,
      "<>": 0x64,
      "L-Ctrl": 0xe0,
      "L-Shift": 0xe1,
      "L-Alt": 0xe2,
      "L-Win": 0xe3,
      "R-Ctrl": 0xe4,
      "R-Shift": 0xe5,
      "R-Alt": 0xe6,
      "R-Win": 0xe7
    });
    return m;
  })();

  // Profiles are dynamic (add/rename/duplicate/delete) and live in settings.json.
  // SEED_PROFILE is the very first profile created on a fresh install; everything
  // else is created at runtime by the user.
  const SEED_PROFILE = {
    id: "p1",
    name: "Default",
    state: {}
  };

  // Migrate the old per-key blob shape ({"profile-p1": {...}, "profile-p2": {...}})
  // to the new {profiles:[...], activeProfile, globals} shape so nobody loses
  // their existing settings file.
  // Every profile's SOCD rows are renumbered once on the way in (see
  // components/socd-model.jsx): a state without the `socdRev` stamp holds the
  // byte older builds sent, not the model number.
  const withSocdMigrated = settings => settings && Array.isArray(settings.profiles) ? {
    ...settings,
    profiles: settings.profiles.map(p => p && p.state ? {
      ...p,
      state: migrateSocdState(p.state)
    } : p)
  } : settings;
  const migrateSettings = raw => withSocdMigrated(migrateSettingsShape(raw));
  const migrateSettingsShape = raw => {
    if (!raw || typeof raw !== "object") return null;
    if (Array.isArray(raw.profiles)) return raw; // already new shape
    const profs = [];
    for (const k of Object.keys(raw)) {
      if (!k.startsWith("profile-")) continue;
      const id = k.slice("profile-".length);
      const nm = id === "default" ? "Default" : id.toUpperCase();
      profs.push({
        id,
        name: nm,
        state: raw[k] || {}
      });
    }
    if (!profs.length) return null;
    return {
      profiles: profs,
      activeProfile: profs[0].id,
      globals: {}
    };
  };

  // Platform passed in the launch URL fragment by app_web.main() (#v=..&pf=darwin).
  // Read at module scope: this must be known BEFORE the first render, which an
  // async bridge call cannot guarantee. null when absent (e.g. opened in a plain
  // browser): the async platform_info result then decides.
  const PLATFORM_HINT = (() => {
    try {
      const m = /[#&]pf=([^&]+)/.exec(window.location.hash || "");
      return m ? decodeURIComponent(m[1]) : null;
    } catch {
      return null;
    }
  })();
  // macOS can never host a virtual gamepad (Apple entitlement, see gamepad.py).
  const PLATFORM_HINT_PAD = PLATFORM_HINT === "darwin" ? false : null;
  const NAV = [{
    id: "keymap",
    label: "Keymap",
    icon: /*#__PURE__*/React.createElement(IKeyboard, {
      size: 14
    })
  }, {
    id: "lighting",
    label: "Lighting",
    icon: /*#__PURE__*/React.createElement(IBulb, {
      size: 14
    })
  }, {
    id: "actuation",
    label: "Actuation",
    icon: /*#__PURE__*/React.createElement(IGauge, {
      size: 14
    })
  }, {
    id: "socd",
    label: "SOCD",
    icon: /*#__PURE__*/React.createElement(ICrosshair, {
      size: 14
    })
  }, {
    id: "gamepad",
    label: "Gamepad",
    icon: /*#__PURE__*/React.createElement(IZap, {
      size: 14
    })
  }, {
    id: "other",
    label: "Settings",
    icon: /*#__PURE__*/React.createElement(ISettings, {
      size: 14
    })
  }];

  /* ============================================================
     Profile dropdown — list, switch, rename, duplicate, delete, add new
     ============================================================ */
  const ProfileDropdown = ({
    profiles,
    activeId,
    onChange,
    onRename,
    onAdd,
    onDuplicate,
    onDelete
  }) => {
    const [open, setOpen] = useState(false);
    const [editing, setEditing] = useState(null);
    const [draft, setDraft] = useState("");
    const ref = useRef(null);
    useEffect(() => {
      const h = e => {
        if (ref.current && !ref.current.contains(e.target)) {
          setOpen(false);
          setEditing(null);
        }
      };
      document.addEventListener("mousedown", h);
      return () => document.removeEventListener("mousedown", h);
    }, []);
    const current = profiles.find(p => p.id === activeId) || profiles[0];
    if (!current) return null;
    const startEdit = p => {
      setEditing(p.id);
      setDraft(p.name);
    };
    const commit = () => {
      if (editing && onRename && draft.trim()) onRename(editing, draft.trim());
      setEditing(null);
    };
    const handleAdd = () => {
      const name = (window.prompt("New profile name", `Profile ${profiles.length + 1}`) || "").trim();
      if (!name) return;
      const dup = window.confirm("Start from a copy of the current profile? (Cancel = start blank.)");
      onAdd(name, dup);
      setOpen(false);
    };
    const handleDelete = p => {
      if (profiles.length <= 1) {
        window.alert("You need at least one profile.");
        return;
      }
      if (!window.confirm(`Delete "${p.name}"? This can't be undone.`)) return;
      onDelete(p.id);
    };
    return /*#__PURE__*/React.createElement("div", {
      className: "relative",
      ref: ref
    }, /*#__PURE__*/React.createElement("button", {
      onClick: () => setOpen(o => !o),
      className: "flex items-center gap-2.5 pl-2 pr-3 h-9 rounded-xl hover:bg-white/[0.04] transition-colors"
    }, /*#__PURE__*/React.createElement("span", {
      className: "grid place-items-center w-6 h-6 rounded-md bg-white/[0.04] text-[var(--text-dim)]"
    }, /*#__PURE__*/React.createElement(IFolder, {
      size: 12
    })), /*#__PURE__*/React.createElement("span", {
      className: "font-display text-[14px] font-medium text-[var(--text)]"
    }, current.name), /*#__PURE__*/React.createElement(IChevronD, {
      size: 13,
      className: `text-[var(--text-faint)] transition-transform ${open ? "rotate-180" : ""}`
    })), open && /*#__PURE__*/React.createElement("div", {
      className: "absolute top-full left-0 mt-1.5 w-[280px] p-1.5 menu-pop z-50 animate-[fadeIn_140ms_ease-out]"
    }, profiles.map(p => {
      const active = p.id === activeId;
      if (editing === p.id) {
        return /*#__PURE__*/React.createElement("div", {
          key: p.id,
          className: "px-1.5 h-9 flex items-center"
        }, /*#__PURE__*/React.createElement("input", {
          autoFocus: true,
          value: draft,
          onChange: e => setDraft(e.target.value),
          onKeyDown: e => {
            if (e.key === "Enter") commit();
            if (e.key === "Escape") setEditing(null);
          },
          onBlur: commit,
          className: "input w-full h-7 px-2 text-[var(--text)] font-display text-[13px] outline-none"
        }));
      }
      return /*#__PURE__*/React.createElement("div", {
        key: p.id,
        className: `w-full flex items-center gap-1 pl-2.5 pr-1 h-9 rounded-lg transition-colors
                            ${active ? "bg-[var(--accent)]/15 text-[var(--text)]" : "text-[var(--text-dim)] hover:bg-white/[0.04] hover:text-[var(--text)]"}`
      }, /*#__PURE__*/React.createElement("button", {
        onClick: () => {
          onChange(p.id);
          setOpen(false);
        },
        className: "flex-1 flex items-center gap-2 text-left min-w-0"
      }, /*#__PURE__*/React.createElement("span", {
        className: "font-display text-[13px] truncate"
      }, p.name), active && /*#__PURE__*/React.createElement(ICheck, {
        size: 12,
        className: "text-[var(--accent)] shrink-0"
      })), /*#__PURE__*/React.createElement("button", {
        onClick: e => {
          e.stopPropagation();
          startEdit(p);
        },
        title: "Rename",
        className: "text-[var(--text-faint)] hover:text-[var(--text)] px-1.5 h-7 grid place-items-center"
      }, /*#__PURE__*/React.createElement(IEdit, {
        size: 11
      })), /*#__PURE__*/React.createElement("button", {
        onClick: e => {
          e.stopPropagation();
          onDuplicate(p.id);
        },
        title: "Duplicate",
        className: "text-[var(--text-faint)] hover:text-[var(--text)] px-1.5 h-7 grid place-items-center"
      }, /*#__PURE__*/React.createElement(ILink, {
        size: 11
      })), /*#__PURE__*/React.createElement("button", {
        onClick: e => {
          e.stopPropagation();
          handleDelete(p);
        },
        title: "Delete",
        disabled: profiles.length <= 1,
        className: "text-[var(--text-faint)] hover:text-rose-300 disabled:text-[var(--text-faint)] disabled:cursor-not-allowed px-1.5 h-7 grid place-items-center"
      }, /*#__PURE__*/React.createElement(ITrash, {
        size: 11
      })));
    }), /*#__PURE__*/React.createElement("div", {
      className: "h-px bg-[var(--line)] my-1.5"
    }), /*#__PURE__*/React.createElement("button", {
      onClick: handleAdd,
      className: "w-full flex items-center gap-2 pl-2.5 pr-1.5 h-9 rounded-lg text-[var(--accent)] hover:bg-[var(--accent)]/10 transition-colors"
    }, /*#__PURE__*/React.createElement(IPlus, {
      size: 12
    }), /*#__PURE__*/React.createElement("span", {
      className: "font-display text-[12.5px] uppercase tracking-[0.14em]"
    }, "New profile"))));
  };

  /* ============================================================
     Top bar — Notion-style page header
     ============================================================ */
  const TopBar = ({
    profiles,
    activeId,
    onProfileChange,
    onRenameProfile,
    onAddProfile,
    onDuplicateProfile,
    onDeleteProfile,
    connected,
    connecting,
    onTogglePair,
    autoConnect,
    setAutoConnect,
    onOpenTheme,
    onOpenSettings,
    saveStatus
  }) => /*#__PURE__*/React.createElement("header", {
    className: "sticky top-0 z-40 bg-[var(--ink)]/70 backdrop-blur-xl border-b border-[var(--line)]"
  }, /*#__PURE__*/React.createElement("div", {
    className: "max-w-[1400px] mx-auto px-6 lg:px-10 h-14 flex items-center gap-3"
  }, /*#__PURE__*/React.createElement("div", {
    className: "flex items-center gap-3"
  }, /*#__PURE__*/React.createElement("img", {
    src: window.__resources && window.__resources.logo || "assets/logo.png",
    alt: "",
    className: "w-8 h-8 drop-shadow-[0_4px_14px_rgba(157,78,221,0.55)]"
  }), /*#__PURE__*/React.createElement("div", {
    className: "hidden md:block leading-tight"
  }, /*#__PURE__*/React.createElement("div", {
    className: "font-display text-[16px] font-bold tracking-[0.14em] text-[var(--text)]"
  }, "Aether"))), /*#__PURE__*/React.createElement("span", {
    className: "mx-3 h-5 w-px bg-[var(--line)]"
  }), /*#__PURE__*/React.createElement(ProfileDropdown, {
    profiles: profiles,
    activeId: activeId,
    onChange: onProfileChange,
    onRename: onRenameProfile,
    onAdd: onAddProfile,
    onDuplicate: onDuplicateProfile,
    onDelete: onDeleteProfile
  }), saveStatus && /*#__PURE__*/React.createElement("span", {
    className: `ml-2 font-mono text-[10px] uppercase tracking-[0.18em] transition-opacity
                          ${saveStatus === "saving" ? "text-[var(--text-faint)]" : saveStatus === "saved" ? "text-emerald-400/80" : "text-rose-400/80"}`
  }, saveStatus === "saving" ? "saving…" : saveStatus === "saved" ? "✓ saved" : "save failed"), /*#__PURE__*/React.createElement("div", {
    className: "ml-auto flex items-center gap-2"
  }, /*#__PURE__*/React.createElement("div", {
    className: "flex items-center gap-2 pl-2.5 pr-3 h-9 rounded-xl border border-[var(--line)]"
  }, /*#__PURE__*/React.createElement("span", {
    className: `relative inline-block w-1.5 h-1.5 rounded-full pulse-ring ${connected ? "bg-[var(--good)] text-[var(--good)]" : "bg-[var(--text-faint)] text-[var(--text-faint)]"}`
  }), /*#__PURE__*/React.createElement("span", {
    className: "font-display text-[12.5px] tracking-[0.04em] text-[var(--text)]"
  }, "WIN 60 HE"), /*#__PURE__*/React.createElement("span", {
    className: `font-mono text-[9.5px] uppercase tracking-[0.2em] ml-1 ${connected ? "text-[var(--good)]/85" : "text-[var(--text-faint)]"}`
  }, connected ? "Linked" : "Offline")), /*#__PURE__*/React.createElement("label", {
    className: "flex items-center gap-1.5 pl-2 pr-2.5 h-9 rounded-xl border border-[var(--line)] cursor-pointer select-none",
    title: "Connect to the keyboard automatically when the app opens"
  }, /*#__PURE__*/React.createElement("span", {
    onClick: () => setAutoConnect(!autoConnect),
    className: `w-3.5 h-3.5 rounded border grid place-items-center transition
                            ${autoConnect ? "border-[var(--accent)] bg-[var(--accent)]/20" : "border-[var(--line)] bg-white/[0.02]"}`
  }, autoConnect && /*#__PURE__*/React.createElement(ICheck, {
    size: 9,
    className: "text-[var(--accent)]"
  })), /*#__PURE__*/React.createElement("span", {
    className: "font-display text-[10px] uppercase tracking-[0.16em] text-[var(--text-dim)]"
  }, "Auto")), /*#__PURE__*/React.createElement("button", {
    onClick: onOpenTheme,
    className: "flex items-center gap-2 pl-2.5 pr-3 h-9 rounded-xl border border-[var(--line)] text-[var(--text-dim)] hover:text-[var(--text)] hover:border-[color-mix(in_srgb,var(--accent)_30%,transparent)] transition-colors"
  }, /*#__PURE__*/React.createElement("span", {
    className: "w-3.5 h-3.5 rounded-full ring-1 ring-white/15",
    style: {
      background: "var(--accent-gradient, var(--accent))"
    }
  }), /*#__PURE__*/React.createElement("span", {
    className: "font-display text-[12px] uppercase tracking-[0.16em]"
  }, "Theme")), /*#__PURE__*/React.createElement("button", {
    onClick: onTogglePair,
    disabled: connecting,
    className: `flex items-center gap-2 pl-2.5 pr-3 h-9 rounded-xl border transition-all disabled:opacity-60
                      ${connected ? "border-emerald-400/30 bg-emerald-500/10 text-emerald-200 hover:bg-emerald-500/15" : "border-[var(--accent)]/40 bg-[var(--accent)]/12 text-[var(--accent)] hover:bg-[var(--accent)]/20"}`
  }, connected ? /*#__PURE__*/React.createElement(IPower, {
    size: 13
  }) : /*#__PURE__*/React.createElement(IPlug, {
    size: 13
  }), /*#__PURE__*/React.createElement("span", {
    className: "font-display text-[12px] uppercase tracking-[0.16em]"
  }, connecting ? "…" : connected ? "Connected" : "Pair")), /*#__PURE__*/React.createElement("button", {
    title: "Settings",
    onClick: onOpenSettings,
    className: "w-9 h-9 rounded-xl border border-[var(--line)] text-[var(--text-dim)] hover:text-[var(--text)] hover:border-[color-mix(in_srgb,var(--accent)_30%,transparent)] grid place-items-center transition-colors"
  }, /*#__PURE__*/React.createElement(ISettings, {
    size: 14
  })))));

  /* ============================================================
     Segmented pill nav
     ============================================================ */
  const SectionNav = ({
    section,
    setSection
  }) => /*#__PURE__*/React.createElement("div", {
    className: "flex justify-center"
  }, /*#__PURE__*/React.createElement("div", {
    className: "inline-flex gap-1 p-1 rounded-2xl border border-[var(--line)] backdrop-blur-md"
  }, NAV.map(n => {
    const active = section === n.id;
    return /*#__PURE__*/React.createElement("button", {
      key: n.id,
      onClick: () => setSection(n.id),
      className: `relative flex items-center gap-2 px-4 h-9 rounded-xl font-display text-[12px] uppercase tracking-[0.18em] transition-all
                        ${active ? "pill-active" : "text-[var(--text-dim)] hover:text-[var(--text)] hover:bg-white/[0.03]"}`
    }, /*#__PURE__*/React.createElement("span", {
      className: active ? "text-[var(--accent)]" : ""
    }, n.icon), n.label);
  })));

  /* ============================================================
     Hero — keyboard preview card
     ============================================================ */
  const HeroCard = ({
    children,
    badge,
    breadcrumb
  }) => /*#__PURE__*/React.createElement("section", {
    className: "surface rounded-3xl px-6 lg:px-10 py-7 relative overflow-hidden"
  }, /*#__PURE__*/React.createElement("div", {
    "aria-hidden": true,
    className: "absolute -top-32 left-1/2 -translate-x-1/2 w-[820px] h-[420px] rounded-[50%] opacity-30 pointer-events-none blur-3xl",
    style: {
      background: "var(--accent-gradient, var(--accent))"
    }
  }), /*#__PURE__*/React.createElement("div", {
    className: "relative"
  }, /*#__PURE__*/React.createElement("div", {
    className: "flex items-center justify-between mb-5"
  }, /*#__PURE__*/React.createElement("div", {
    className: "font-mono text-[10px] uppercase tracking-[0.28em] text-[var(--text-faint)]"
  }, breadcrumb), badge), children));

  /* ============================================================
     App
     ============================================================ */
  // Startup update gate: first-run opt-out prompt + the auto-install overlay.
  // Driven by App's `updGate` state machine (idle | firstrun | updating | done | error).
  function UpdateGate({
    gate,
    onChoose,
    onDismiss,
    onRetry
  }) {
    if (!gate || gate.phase === "idle") return null;
    // Above the setup wizard (zIndex 9999): on a true first run the update
    // decision is asked first, then dismisses to reveal onboarding underneath.
    const backdrop = "fixed inset-0 z-[10000] flex items-center justify-center bg-black/60 backdrop-blur-sm";
    const card = "w-[430px] max-w-[92vw] rounded-2xl border border-[var(--line)] bg-[#0b1016] shadow-2xl p-5";
    const btnPrimary = "px-3 h-9 rounded-md border border-[var(--accent)]/40 bg-[var(--accent)]/15 text-[var(--accent)] font-display text-[10.5px] uppercase tracking-[0.16em] hover:bg-[var(--accent)]/25";
    const btnGhost = "px-3 h-9 rounded-md border border-[var(--line)] bg-white/[0.02] text-[var(--text)] font-display text-[10.5px] uppercase tracking-[0.16em] hover:border-[color-mix(in_srgb,var(--accent)_30%,transparent)]";
    if (gate.phase === "firstrun") {
      return /*#__PURE__*/React.createElement("div", {
        className: backdrop
      }, /*#__PURE__*/React.createElement("div", {
        className: card
      }, /*#__PURE__*/React.createElement("div", {
        className: "font-display text-[14px] uppercase tracking-[0.16em] text-[var(--text)]"
      }, "Keep Aether up to date?"), /*#__PURE__*/React.createElement("div", {
        className: "text-[12.5px] text-[var(--text-dim)] mt-2 leading-relaxed"
      }, "Aether can install new releases automatically when you open it. You can change this any time in Settings."), /*#__PURE__*/React.createElement("div", {
        className: "mt-4 flex gap-2"
      }, /*#__PURE__*/React.createElement("button", {
        onClick: () => onChoose(true),
        className: btnPrimary
      }, "Yes, auto-update"), /*#__PURE__*/React.createElement("button", {
        onClick: () => onChoose(false),
        className: btnGhost
      }, "No, I'll check manually"))));
    }
    const dismissable = gate.phase === "done" || gate.phase === "error";
    return /*#__PURE__*/React.createElement("div", {
      className: backdrop
    }, /*#__PURE__*/React.createElement("div", {
      className: card
    }, /*#__PURE__*/React.createElement("div", {
      className: "font-display text-[14px] uppercase tracking-[0.16em] text-[var(--text)]"
    }, gate.phase === "error" ? "Update error" : "Updating Aether"), /*#__PURE__*/React.createElement("div", {
      className: `text-[12.5px] mt-2 leading-relaxed ${gate.phase === "error" ? "text-rose-300/90" : "text-[var(--text-dim)]"}`
    }, gate.msg || "Working…"), gate.phase === "updating" && /*#__PURE__*/React.createElement("div", {
      className: "mt-3 h-1 rounded-full bg-white/[0.06] overflow-hidden"
    }, /*#__PURE__*/React.createElement("div", {
      className: "h-full bg-[var(--accent)]/70 animate-pulse",
      style: {
        width: "40%"
      }
    })), dismissable && /*#__PURE__*/React.createElement("div", {
      className: "mt-4 flex justify-end gap-2"
    }, gate.retry && onRetry && /*#__PURE__*/React.createElement("button", {
      onClick: onRetry,
      className: btnPrimary
    }, "Try again"), /*#__PURE__*/React.createElement("button", {
      onClick: onDismiss,
      className: btnGhost
    }, gate.phase === "done" ? "OK" : "Dismiss"))));
  }
  function App() {
    const [theme, setTheme] = useTheme();
    const [themeOpen, setThemeOpen] = useState(false);
    // First-run setup wizard: open until the user finishes/skips it once.
    const [wizardOpen, setWizardOpen] = useState(() => {
      try {
        return localStorage.getItem("aether-setup-done") !== "1";
      } catch {
        return false;
      }
    });
    const closeWizard = () => {
      try {
        localStorage.setItem("aether-setup-done", "1");
      } catch {}
      setWizardOpen(false);
    };
    const [submitOpen, setSubmitOpen] = useState(false);

    // ---- auto-update on launch (first-run opt-out) ----
    // On mount, read the persisted preference: null -> first-run prompt; true ->
    // silently check and auto-install; false -> nothing. The updating overlay only
    // appears once an update is confirmed, so there is no flash when up to date.
    const [updGate, setUpdGate] = useState({
      phase: "idle",
      info: null,
      msg: ""
    });
    const updRan = useRef(false);
    const dismissUpdate = () => setUpdGate({
      phase: "idle",
      info: null,
      msg: ""
    });
    // `manual` is true only when the user asked (the Try again button below):
    // the launch-time flow never passes it, so it never retries a failed install.
    const runUpdateFlow = async (api, showChecking, manual) => {
      if (showChecking) setUpdGate({
        phase: "updating",
        info: null,
        msg: "Checking for updates…"
      });
      let chk;
      try {
        chk = await api.check_update();
      } catch {
        if (showChecking) dismissUpdate();
        return;
      }
      if (!chk || !chk.ok || !chk.update) {
        if (showChecking) dismissUpdate();
        return;
      }
      setUpdGate({
        phase: "updating",
        info: chk,
        msg: `Updating Aether to v${chk.latest}…`
      });
      // Poll download progress so the launch overlay reports movement rather than
      // sitting on one line for a ~20 MB download.
      let poll = null;
      if (api.update_progress) {
        poll = setInterval(async () => {
          try {
            const p = await api.update_progress();
            if (!p?.ok) return;
            const mb = n => (n / 1048576).toFixed(1);
            if (p.phase === "downloading" && p.total) {
              setUpdGate(g => g.phase === "updating" ? {
                ...g,
                msg: `Downloading v${chk.latest}… ${p.pct}%  (${mb(p.done)} / ${mb(p.total)} MB)`
              } : g);
            } else if (p.phase === "verified") {
              setUpdGate(g => g.phase === "updating" ? {
                ...g,
                msg: "Verifying download…"
              } : g);
            }
          } catch {}
        }, 400);
      }
      const stopPoll = () => {
        if (poll) {
          clearInterval(poll);
          poll = null;
        }
      };
      try {
        const r = await api.apply_update(chk.asset_url, chk.asset_name, chk.asset_size, chk.asset_sha256, !!manual);
        stopPoll();
        if (!r || !r.ok) {
          setUpdGate({
            phase: "error",
            info: chk,
            msg: r?.error || "update failed"
          });
          return;
        }
        if (r.quit) setUpdGate({
          phase: "done",
          info: chk,
          msg: "Installer launched — Aether will close and reopen."
        });else if (r.restart) setUpdGate({
          phase: "done",
          info: chk,
          msg: "Update installed — quit and reopen Aether to apply it."
        });else setUpdGate({
          phase: "done",
          info: chk,
          // Skipped because this version failed to install before:
          // nothing was downloaded, and a click may retry it.
          retry: r.action === "skipped" && !!r.manual,
          msg: window.AetherSections.updateDownloadedText(r, "Downloaded.")
        });
      } catch (e) {
        stopPoll();
        setUpdGate({
          phase: "error",
          info: chk,
          msg: String(e)
        });
      }
    };
    const retryUpdate = () => {
      const api = getApi();
      if (api) runUpdateFlow(api, true, true);
    };
    const chooseAutoUpdate = async yes => {
      const api = getApi();
      try {
        await api?.set_auto_update?.(yes);
      } catch {}
      if (yes) await runUpdateFlow(api, true);else dismissUpdate();
    };
    useEffect(() => {
      let tries = 0,
        timer = null;
      const run = async () => {
        const api = getApi();
        if (!api?.get_auto_update) {
          if (tries++ < 40) timer = setTimeout(run, 200);
          return;
        }
        if (updRan.current) return;
        updRan.current = true;
        let pref;
        try {
          const r = await api.get_auto_update();
          pref = r && r.autoUpdate;
        } catch {
          return;
        }
        if (pref === null || pref === undefined) setUpdGate({
          phase: "firstrun",
          info: null,
          msg: ""
        });else if (pref === true) runUpdateFlow(api, false);
      };
      run();
      return () => {
        if (timer) clearTimeout(timer);
      };
    }, []);

    // User zoom multiplier (top-bar − / % / + control), on top of the auto-fit.
    const [uiZoom, setUiZoom] = useState(() => {
      const v = parseFloat(localStorage.getItem("aether-zoom"));
      return v > 0 ? v : 1;
    });
    useEffect(() => {
      try {
        localStorage.setItem("aether-zoom", String(uiZoom));
      } catch {}
    }, [uiZoom]);

    // Scale only the WORKSPACE (widgets) to the window — the top bar stays fixed.
    // CSS `zoom` (not transform) scales the coordinate system itself, so widget
    // drag/resize pointer math stays correct. Fit the design canvas to the area
    // below the top bar, then apply the user's zoom multiplier.
    useEffect(() => {
      const DESIGN_W = 1480,
        DESIGN_H = 900,
        TOPBAR = 64;
      const fit = () => {
        const base = Math.min(window.innerWidth / DESIGN_W, (window.innerHeight - TOPBAR) / DESIGN_H);
        const el = document.getElementById("desktop-main");
        if (el) el.style.setProperty("--ws-zoom", String(Math.max(0.4, Math.min(base * uiZoom, 2.4))));
      };
      fit();
      window.addEventListener("resize", fit);
      return () => window.removeEventListener("resize", fit);
    }, [uiZoom]);

    // Ctrl + mouse wheel over the workspace zooms in/out.
    useEffect(() => {
      const el = document.getElementById("desktop-main");
      if (!el) return;
      const onWheel = e => {
        if (!e.ctrlKey) return;
        e.preventDefault();
        const step = e.deltaY < 0 ? 0.08 : -0.08;
        setUiZoom(z => Math.max(0.5, Math.min(2, +(z + step).toFixed(2))));
      };
      el.addEventListener("wheel", onWheel, {
        passive: false
      });
      return () => el.removeEventListener("wheel", onWheel);
    }, []);

    // Connection is OFF until the user pairs (or auto-connect is enabled).
    const [connected, setConnected] = useState(false);
    const [connecting, setConnecting] = useState(false);
    const [autoConnect, setAutoConnect] = useState(() => {
      // ON unless the user turned it off ("0"). Without it, a board that
      // re-enumerates (replug, Poll Rate) is never reconnected.
      try {
        return localStorage.getItem("aether-autoconnect") !== "0";
      } catch {
        return true;
      }
    });
    // Dashboard is the landing tab. A remembered tab (globals.section) still
    // wins, except once: settings written before the Dashboard existed lack
    // globals.dashboardIntro, so the first launch after the update lands here.
    const [section, setSection] = useState("dashboard");

    // ---- board awareness (additive; single-board path unchanged) --------------
    // `board` mirrors get_board().active; `boardRoster` mirrors list_boards().boards
    // (each entry carries live `connected` / `active` flags). Stays null/[] when
    // the bridge is absent, which renders exactly the pre-board-awareness UI.
    const [board, setBoard] = useState(null);
    const [boardRoster, setBoardRoster] = useState([]);
    const [boardSwitching, setBoardSwitching] = useState(false);
    // Honest-failure notices: [{id, feature, msg}] fed by the apiCall unsupported tap.
    const [boardNotices, setBoardNotices] = useState([]);

    // Dynamic profile list + the currently active id.
    const [profiles, setProfiles] = useState([{
      ...SEED_PROFILE
    }]);
    const [activeId, setActiveId] = useState(SEED_PROFILE.id);
    // The big "is settings ready to start saving" flag. Stays true (= block saves)
    // until the first hydration attempt finishes, success or fail.
    const [hydrated, setHydrated] = useState(false);
    const [saveStatus, setSaveStatus] = useState(null); // null | "saving" | "saved" | "error"

    const [layer, setLayer] = useState("default");

    // Empty by default. Actuation/dead-band changes are only sent for the
    // selected keys; with nothing selected they're a no-op (use "Select All" to
    // hit every key) so the whole board is never overwritten by accident.
    const [selectedKeys, setSelectedKeys] = useState(() => new Set());
    const [actuation, setActuation] = useState(1.70);
    const [rtPress, setRtPress] = useState(0.05);
    const [rtRelease, setRtRelease] = useState(0.05);
    const [rtEnabled, setRtEnabled] = useState(false);
    const [polling, setPolling] = useState(8);
    const [travelTest, setTravelTest] = useState(false);
    const [liveDepths, setLiveDepths] = useState(null); // real per-key travel (mm)
    const [lightFrame, setLightFrame] = useState(null); // live effect frame {code:[r,g,b]}
    const [calibrating, setCalibrating] = useState(false);
    const [calibratedKeys, setCalibratedKeys] = useState(() => new Set()); // codes confirmed calibrated by firmware
    const [lightNonce, setLightNonce] = useState(0); // bump to force-resend lighting (e.g. after calibration)
    const [deadTop, setDeadTop] = useState(0.04);
    const [deadBottom, setDeadBottom] = useState(0.05);
    const [switchId, setSwitchId] = useState("hm1");
    // Per-key actuation as the firmware actually stores it. Populated by reading
    // the device on connect and after every Apply so the board renders each key
    // with its own value instead of mirroring the global slider everywhere.
    const [perKeyActuation, setPerKeyActuation] = useState({});
    // Per-key trigger mode + stored RT pair from the same read-back
    // ({code: {mode, travel_mm, rt_press_mm, rt_release_mm}}; boards whose
    // driver cannot report it leave this empty).
    const [perKeyTrigger, setPerKeyTrigger] = useState({});

    // Gamepad: virtual-pad capture + key→control mappings.
    const DEFAULT_PAD_MAP = [{
      key: "A",
      axis: "LX",
      direction: -1,
      threshold_mm: 1.5
    }, {
      key: "D",
      axis: "LX",
      direction: 1,
      threshold_mm: 1.5
    }, {
      key: "W",
      axis: "RT",
      direction: 1,
      threshold_mm: 1.5
    }, {
      key: "S",
      axis: "LT",
      direction: 1,
      threshold_mm: 1.5
    }, {
      key: "Space",
      axis: "BTN_A",
      direction: 1,
      threshold_mm: 1.0
    }];
    // Seeded synchronously from the launch URL (#...&pf=darwin) so a section the
    // platform cannot support never renders even once; platform_info then confirms
    // it over the bridge. null = genuinely unknown (opened outside the webview).
    const [padSupported, setPadSupported] = useState(PLATFORM_HINT_PAD);
    const [gamepadOn, setGamepadOn] = useState(false);
    const [gamepadMap, setGamepadMap] = useState(DEFAULT_PAD_MAP);

    // Out-of-the-box: RGB radar (user pref).
    const [colors, setColors] = useState(["#ff0040", "#ff8a00", "#ffd400", "#1eff7a", "#00b7ff", "#9d4edd"]);
    const [bgColor, setBgColor] = useState("#000000");
    const [perKeyColors, setPerKeyColors] = useState({});
    const [zones, setZones] = useState([]); // effect zones for Custom mode
    const [pattern, setPattern] = useState("radar");
    const [brightness, setBrightness] = useState(100);
    const [speed, setSpeed] = useState(60);
    const [power, setPower] = useState(true);
    const [fullColor, setFullColor] = useState(false); // rainbow / full-spectrum
    const [direction, setDirection] = useState(0); // 0→ 1← 2↑ 3↓
    const [striOrient, setStriOrient] = useState("v"); // striation: v|h|both
    const [bgBright, setBgBright] = useState(100); // background brightness %

    // (The SOCD "switch hotkey" toggle and global SOCD mode were saved but
    // never sent anywhere, so they are gone. Old settings.json profiles that
    // still carry hotkeyEnabled / socdMode load fine: applyState ignores
    // unknown keys. Each pair's own "Model" is what the keyboard uses.)
    // SOCD profiles live here (not inside SOCDSection) so they persist + save.
    const [socdProfiles, setSocdProfiles] = useState([{
      id: "SOCD1",
      k1: "A",
      k2: "D",
      mode: 1,
      active: true
    }, {
      id: "SOCD2",
      k1: "W",
      k2: "S",
      mode: 1
    }]);
    const [socdActive, setSocdActive] = useState("SOCD1");

    // ---- per-profile persistence ----------------------------------------------
    // applyingRef blocks the save effect while we hydrate (mount OR profile
    // switch). Starts true so the very first render doesn't clobber the file
    // before load_settings has a chance to run.
    const applyingRef = useRef(true);
    const collectState = () => ({
      pattern,
      colors,
      bgColor,
      brightness,
      speed,
      power,
      fullColor,
      direction,
      striOrient,
      bgBright,
      perKeyColors,
      zones,
      actuation,
      rtPress,
      rtRelease,
      rtEnabled,
      polling,
      deadTop,
      deadBottom,
      switchId,
      socdProfiles,
      socdActive,
      socdRev: SOCD_REV,
      layer,
      gamepadMap
    });
    const applyState = s => {
      if (!s) return;
      // A profile, backup or wizard import written before the SOCD renumbering.
      s = migrateSocdState(s);
      applyingRef.current = true;
      const set = (v, fn) => {
        if (v !== undefined) fn(v);
      };
      set(s.pattern, setPattern);
      set(s.colors, setColors);
      set(s.bgColor, setBgColor);
      set(s.brightness, setBrightness);
      set(s.speed, setSpeed);
      set(s.power, setPower);
      set(s.fullColor, setFullColor);
      set(s.direction, setDirection);
      set(s.bgBright, setBgBright);
      set(s.striOrient, setStriOrient);
      set(s.perKeyColors, setPerKeyColors);
      set(s.zones, setZones);
      set(s.actuation, setActuation);
      set(s.rtPress, setRtPress);
      set(s.rtRelease, setRtRelease);
      set(s.rtEnabled, setRtEnabled);
      set(s.polling, setPolling);
      set(s.deadTop, setDeadTop);
      set(s.deadBottom, setDeadBottom);
      set(s.switchId, setSwitchId);
      set(s.socdProfiles, setSocdProfiles);
      set(s.socdActive, setSocdActive);
      set(s.layer, setLayer);
      set(s.gamepadMap, setGamepadMap);
      setTimeout(() => {
        applyingRef.current = false;
      }, 80);
    };

    // Hydrate from settings.json once the pywebview bridge is ready. We poll
    // because Edge WebView2 sometimes mounts the bridge after first render, and
    // a one-shot load misses the window — which is the bug that made nothing
    // ever persist.
    useEffect(() => {
      let cancelled = false;
      const tryLoad = async (attempt = 0) => {
        if (cancelled) return;
        if (!window.pywebview?.api?.load_settings) {
          if (attempt < 50) setTimeout(() => tryLoad(attempt + 1), 100);else {
            applyingRef.current = false;
            setHydrated(true);
          }
          return;
        }
        try {
          const r = await window.pywebview.api.load_settings();
          if (cancelled) return;
          const migrated = r && r.ok ? migrateSettings(r.settings) : null;
          if (migrated && migrated.profiles && migrated.profiles.length) {
            setProfiles(migrated.profiles);
            const aid = migrated.activeProfile && migrated.profiles.find(p => p.id === migrated.activeProfile) ? migrated.activeProfile : migrated.profiles[0].id;
            setActiveId(aid);
            const active = migrated.profiles.find(p => p.id === aid);
            if (active?.state) applyState(active.state);
            if (migrated.globals?.autoConnect !== undefined) setAutoConnect(!!migrated.globals.autoConnect);
            if (migrated.globals?.section && migrated.globals?.dashboardIntro) setSection(migrated.globals.section === "other" ? "settings" : migrated.globals.section);
          }
        } catch {}
        setTimeout(() => {
          applyingRef.current = false;
          setHydrated(true);
        }, 100);
      };
      tryLoad();
      return () => {
        cancelled = true;
      };
    }, []);

    // Mirror the live state into the active profile's `state` slot whenever
    // anything changes — but only after hydration. Saves immediately (no
    // debounce) because Python json.dump is microseconds and a close-too-fast
    // window was a real source of "settings didn't persist". A tiny 120ms debounce
    // coalesces bursts (sliders) without risking lost writes on quick exits.
    const saveTimer = useRef(null);
    useEffect(() => {
      if (!hydrated || applyingRef.current) return;
      const state = collectState();
      setProfiles(ps => {
        const next = ps.map(p => p.id === activeId ? {
          ...p,
          state
        } : p);
        // Persist the whole blob (profiles + active id + globals).
        clearTimeout(saveTimer.current);
        saveTimer.current = setTimeout(() => {
          if (!window.pywebview?.api?.save_settings) return;
          setSaveStatus("saving");
          const blob = {
            profiles: next,
            activeProfile: activeId,
            globals: {
              autoConnect,
              section,
              dashboardIntro: true
            }
          };
          Promise.resolve(window.pywebview.api.save_settings(blob)).then(r => {
            setSaveStatus(r && r.ok ? "saved" : "error");
            setTimeout(() => setSaveStatus(null), 1400);
          }).catch(() => {
            setSaveStatus("error");
            setTimeout(() => setSaveStatus(null), 1400);
          });
        }, 120);
        return next;
      });
    }, [hydrated, activeId, pattern, colors, bgColor, brightness, speed, power, fullColor, direction, striOrient, bgBright, perKeyColors, zones, actuation, rtPress, rtRelease, rtEnabled, polling, deadTop, deadBottom, switchId, socdProfiles, socdActive, layer, gamepadMap, autoConnect, section]);

    // Force a synchronous flush before the window closes / page unloads, so the
    // 120ms debounce never costs us the last edit.
    useEffect(() => {
      const flush = () => {
        if (!window.pywebview?.api?.save_settings || !hydrated) return;
        const state = collectState();
        const ps = profiles.map(p => p.id === activeId ? {
          ...p,
          state
        } : p);
        try {
          window.pywebview.api.save_settings({
            profiles: ps,
            activeProfile: activeId,
            globals: {
              autoConnect,
              section,
              dashboardIntro: true
            }
          });
        } catch {}
      };
      window.addEventListener("beforeunload", flush);
      window.addEventListener("pagehide", flush);
      return () => {
        window.removeEventListener("beforeunload", flush);
        window.removeEventListener("pagehide", flush);
      };
    });

    // ---- profile management actions -------------------------------------------
    const switchProfile = id => {
      if (id === activeId) return;
      const p = profiles.find(x => x.id === id);
      if (!p) return;
      setActiveId(id);
      applyState(p.state || {});
    };
    const renameProfile = (id, name) => {
      setProfiles(ps => ps.map(p => p.id === id ? {
        ...p,
        name
      } : p));
    };
    const addProfile = (name, duplicateCurrent = false) => {
      const newId = "p_" + Date.now().toString(36);
      const seed = duplicateCurrent ? collectState() : {};
      setProfiles(ps => [...ps, {
        id: newId,
        name: name || `Profile ${ps.length + 1}`,
        state: seed
      }]);
      // Switch to it; if duplicating we already have the right state in memory.
      setActiveId(newId);
      if (!duplicateCurrent) applyState({});
    };
    const duplicateProfile = id => {
      const src = profiles.find(p => p.id === id);
      if (!src) return;
      const newId = "p_" + Date.now().toString(36);
      setProfiles(ps => [...ps, {
        id: newId,
        name: `${src.name} (copy)`,
        state: JSON.parse(JSON.stringify(src.state || {}))
      }]);
    };
    const deleteProfile = id => {
      if (profiles.length <= 1) return;
      const remain = profiles.filter(p => p.id !== id);
      setProfiles(remain);
      if (activeId === id) {
        setActiveId(remain[0].id);
        applyState(remain[0].state || {});
      }
    };
    const keyboardMode = section === "actuation" ? "actuation" : section === "lighting" ? "lighting" : section === "socd" ? "socd" : "keymap";
    const ledMap = useMemo(() => {
      if (section !== "lighting") return {};
      const m = {};
      // Effect color depends on pattern. For "static" all keys = colors[0].
      // For others we cycle palette across keys. bgColor underlies un-effect keys.
      // COLOR HONESTY: previewSimColor (workspaces/lighting.jsx, shared with the
      // verification harness) knows that a mode dispatching to the BOARD's
      // firmware only ever receives colors[0] + bgColor — so the schematic must
      // not scatter the rest of the palette (the out-of-the-box seed above
      // contains #ffd400: that is the literal yellow that appeared inside a
      // purple firmware twinkle over white). For legacy grid ids on host-engine
      // boards (the shipped Win60 surface) and when the helper is missing, the
      // inline sim below is byte-identical to the previous shipped code.
      const LBH = window.AetherWorkspaces && window.AetherWorkspaces.LIGHTING_BOARD;
      const bl = board && board.lighting || null;
      window.AetherKeyboard.KB_ROWS.flat().forEach(([_, __, code], idx) => {
        if (perKeyColors[code]) {
          m[code] = perKeyColors[code];
          return;
        }
        if (LBH && LBH.previewSimColor) {
          m[code] = LBH.previewSimColor(bl, {
            pattern,
            colors,
            bgColor
          }, idx);
          return;
        }
        if (pattern === "static") {
          m[code] = colors[0];
          return;
        }
        // Simulated effect: every nth key gets an effect color, rest = bg
        const hit = idx % 6 === 0 || colors.length === 1;
        m[code] = hit ? colors[idx % colors.length] : bgColor;
      });
      return m;
    }, [section, colors, bgColor, perKeyColors, pattern, board]);
    const selectedKey = useMemo(() => Array.from(selectedKeys)[0] || null, [selectedKeys]);

    /* ===== HID bridge: handlers ===== */
    // Pair button -> real connect / disconnect.
    const togglePair = () => {
      if (connecting) return;
      setConnecting(true);
      if (connected) {
        apiCall("disconnect").then(() => {
          setConnected(false);
          setLiveDepths(null);
        }).finally(() => setConnecting(false));
      } else {
        apiCall("connect").then(r => setConnected(!!(r && r.ok))).finally(() => setConnecting(false));
      }
    };

    /* ===== board awareness: fetch, switch, honest failures ===== */
    // Refresh the active board + the live roster. Safe no-op without a bridge.
    // Both setters dedupe by content: the bridge hands back a fresh object on
    // every poll, and swapping identity for identical data would re-render the
    // whole App (ctx is rebuilt from `board`) every 5 s for nothing.
    const sameJson = (a, b) => JSON.stringify(a) === JSON.stringify(b);
    // The on-screen keyboard follows the active board's physical layout.
    useEffect(() => {
      const KBm = window.AetherKeyboard;
      if (KBm && KBm.setLayout) KBm.setLayout(board && board.uiLayout || "60");
    }, [board && board.uiLayout]);
    const refreshBoards = async () => {
      try {
        const g = await apiCall("get_board");
        if (g && g.active !== undefined) {
          const next = g.active || null;
          setBoard(prev => sameJson(prev, next) ? prev : next);
        }
        const l = await apiCall("list_boards");
        if (l && l.ok && Array.isArray(l.boards)) setBoardRoster(prev => sameJson(prev, l.boards) ? prev : l.boards);
      } catch {}
    };

    // Fetch once when the bridge comes up, then poll slowly so plugging in a
    // second board (or pulling one) updates the picker without a restart.
    // Skipped while the window is hidden/minimised: each tick is two bridge
    // calls and a hid.enumerate() on the Python side.
    useEffect(() => {
      let alive = true,
        timer = null,
        iv = null,
        tries = 0;
      const boot = () => {
        if (!alive) return;
        if (!getApi()) {
          if (tries++ < 50) timer = setTimeout(boot, 200);
          return;
        }
        refreshBoards();
        // One-shot: whether this OS can host a virtual gamepad at all. Uses
        // platform_info, NOT gamepad_status: the latter probes ViGEmBus, which
        // constructs a real pad on Windows, and shell chrome must not do that.
        // `gamepad_platform` (can this OS EVER have a pad), not
        // `gamepad_supported` (is a backend loaded right now): Windows/Linux
        // without vgamepad/evdev must keep the tab, it holds the install steps.
        apiCall("platform_info").then(p => {
          if (alive && p && p.ok && typeof p.gamepad_platform === "boolean") setPadSupported(p.gamepad_platform);
        }).catch(() => {});
        iv = setInterval(() => {
          if (alive && !document.hidden) refreshBoards();
        }, 5000);
      };
      boot();
      return () => {
        alive = false;
        if (timer) clearTimeout(timer);
        if (iv) clearInterval(iv);
      };
    }, []);

    // Explicit board switch: select_board tears down the Python session and
    // rebinds device + driver + keymap; mirror that teardown in UI state, then
    // reconnect to the newly selected board. Only ever runs from the picker —
    // a single-board machine can never reach this code path.
    const selectBoard = async slug => {
      if (boardSwitching) return {
        ok: false,
        error: "switch in progress"
      };
      setBoardSwitching(true);
      try {
        const r = await apiCall("select_board", slug);
        if (!r || !r.ok) return r || {
          ok: false,
          error: "select_board failed"
        };
        setConnected(false);
        setLiveDepths(null);
        setLightFrame(null);
        setTravelTest(false);
        setCalibrating(false);
        setCalibratedKeys(new Set());
        setPerKeyActuation({});
        setPerKeyTrigger({});
        setGamepadOn(false);
        if (r.active) setBoard(r.active);
        const c = await apiCall("connect");
        setConnected(!!(c && c.ok));
        await refreshBoards();
        return r;
      } finally {
        setBoardSwitching(false);
      }
    };

    // Surface {unsupported:true} results (backend capability gate) as visible,
    // auto-expiring notices with the backend's own reason string.
    useEffect(() => {
      const onUnsupported = (name, res) => {
        // Prefer the backend's reason; fall back to the feature name, never the
        // raw api method name, so the notice reads like the rest of the app.
        const msg = res && res.error || `${res && res.feature || name} is not supported on this board`;
        const id = Date.now() + Math.random();
        setBoardNotices(ns => ns.some(n => n.msg === msg) ? ns : [...ns.slice(-3), {
          id,
          feature: res && res.feature,
          msg
        }]);
        setTimeout(() => setBoardNotices(ns => ns.filter(n => n.id !== id)), 6000);
      };
      unsupportedListeners.add(onUnsupported);
      return () => unsupportedListeners.delete(onUnsupported);
    }, []);
    const dismissBoardNotice = id => setBoardNotices(ns => ns.filter(n => n.id !== id));
    // Same toast pipe for failures that are not capability gates (a write the
    // board refused, a link that dropped mid-apply). `label` replaces the
    // "Not supported" tag.
    const pushNotice = (msg, {
      label = "Failed",
      feature = null,
      ms = 6000
    } = {}) => {
      if (!msg) return;
      const id = Date.now() + Math.random();
      setBoardNotices(ns => ns.some(n => n.msg === msg) ? ns : [...ns.slice(-3), {
        id,
        feature,
        label,
        msg
      }]);
      setTimeout(() => setBoardNotices(ns => ns.filter(n => n.id !== id)), ms);
    };

    // Keep the active-board snapshot fresh across connect/disconnect (the 5s
    // roster poll would catch it anyway; this just makes it immediate).
    useEffect(() => {
      if (getApi()) refreshBoards();
    }, [connected]);

    // The capability context value — the locked contract for the next wave
    // (shape documented in components/board-context.jsx). Also exposed to the
    // current widget files as ctx.board.
    const boardCtx = makeBoardContextValue ? makeBoardContextValue({
      board,
      roster: boardRoster,
      selectBoard,
      refreshBoards,
      switching: boardSwitching
    }) : null;

    // Polling change restarts the board, so only ever send it on an explicit click.
    // The backend follows the board through the restart (drop off USB, come
    // back, reopen, restore readers/gamepad) and only then returns, so the UI
    // shows "restarting keyboard" and goes Offline for the span: the watchdog
    // stands aside (restartingRef), and the false -> true flip of `connected`
    // re-sends the lighting effect and re-opens Travel Test like any reconnect.
    const [pollRestarting, setPollRestarting] = useState(false);
    const restartingRef = useRef(false);
    const handleSetPolling = async p => {
      if (restartingRef.current) return;
      if (!connected) {
        setPolling(p);
        return;
      }
      restartingRef.current = true;
      setPollRestarting(true);
      // Offline for the restart: every effect that talks to the board is gated
      // on `connected`, so nothing is sent into the handle that is going away.
      setConnected(false);
      setLiveDepths(null);
      try {
        const r = await apiCall("set_poll", p);
        if (r && r.ok) {
          setPolling(p);
          if (!r.restarted || r.reconnected) setConnected(true);else pushNotice("The keyboard restarted but has not come back yet. Aether reconnects when it does.", {
            label: "Restarting"
          });
        } else {
          if (r && !r.unsupported) pushNotice(`Polling rate not changed: ${r && r.error || "no reply"}`);
          const s = await apiCall("status");
          setConnected(!!(s && s.connected));
        }
      } finally {
        restartingRef.current = false;
        setPollRestarting(false);
      }
    };
    const handleCalibrate = start => {
      setCalibrating(start);
      if (start) setCalibratedKeys(new Set());
      apiCall("calibrate", start, false); // lighting keeps running during calibration
    };

    // Gamepad: push the current map then toggle capture on/off.
    const [gamepadError, setGamepadError] = useState(null); // {msg, needsDriver}
    const handleGamepadToggle = on => {
      if (on) setGamepadError(null);
      // pywebview runs every bridge call on its own thread, so two back-to-back
      // calls are NOT ordered. Push the map first and only then enable capture,
      // or the pad could open with the previous map and immediately reopen.
      // The toggle only shows the new state once the backend confirmed it.
      const prep = on ? apiCall("set_gamepad_map", gamepadMap) : Promise.resolve({
        ok: true
      });
      prep.then(m => m && m.ok === false ? m : apiCall("set_gamepad_capture", on)).then(r => {
        if (!(r && r.ok)) {
          if (on) setGamepadOn(false);
          setGamepadError({
            msg: r && r.error || "failed",
            needsDriver: !!(r && r.needs_vigembus)
          });
        } else {
          setGamepadOn(on);
          setGamepadError(null);
          if (on) padMapOk.current = gamepadMap; // the map capture runs with
        }
      });
    };
    const handleInstallVigem = async () => {
      setGamepadError({
        msg: "installing ViGEmBus (approve the UAC prompt)…",
        needsDriver: false,
        installing: true
      });
      const r = await apiCall("install_vigembus");
      if (r && r.ok) setGamepadError({
        msg: "ViGEmBus installed — try capture again.",
        needsDriver: false
      });else setGamepadError({
        msg: r && r.error || "install failed",
        needsDriver: true
      });
    };
    // Capture off: the map is only local state (pushed when capture turns on).
    // Capture on: it goes live. The editor follows the input immediately (its
    // threshold slider fires per drag step, and every live apply reopens the
    // virtual pad, so waiting for each round trip would make it unusable), but
    // a map the backend REFUSES never sticks: the editor snaps back to the last
    // map the backend accepted and the error is shown. Only the newest request
    // decides (a drag sends many).
    const padMapOk = useRef(null); // last map the backend accepted
    const padMapSeq = useRef(0);
    const handleGamepadMapApply = async map => {
      if (padMapOk.current === null) padMapOk.current = gamepadMap;
      setGamepadMap(map);
      if (!gamepadOn) {
        padMapOk.current = map;
        return {
          ok: true
        };
      }
      const seq = ++padMapSeq.current;
      const r = await apiCall("set_gamepad_map", map);
      if (seq !== padMapSeq.current) return r;
      if (r && r.ok) {
        padMapOk.current = map;
        setGamepadError(null);
      } else {
        setGamepadMap(padMapOk.current);
        setGamepadError({
          msg: r && r.error || "gamepad map not applied",
          needsDriver: !!(r && r.needs_vigembus)
        });
        // set_gamepad_map reopens the pad; a failed reopen leaves capture off.
        const s = await apiCall("gamepad_status");
        if (s && s.ok && !s.capturing) setGamepadOn(false);
      }
      return r;
    };
    const handlePickSwitch = id => {
      // Pass the registry switch id itself: Api.set_switch_codes resolves it
      // against THE ACTIVE BOARD's `actuation.switches` table and fails closed on
      // an unknown id. (A hardcoded id→code table here would silently send the
      // Win60's bytes to every other board.)
      // A board that declares no table (or no board data at all — registry
      // unreadable) can only take a raw code, so keep the legacy Win60 bytes
      // for exactly that case.
      const table = board && board.actuation && board.actuation.switches;
      const legacy = {
        hm1: 1,
        hh1: 2,
        cy1: 3,
        tc1: 5
      };
      const arg = Array.isArray(table) && table.length ? String(id) : legacy[id] || 1;
      if (!connected) {
        setSwitchId(id);
        return Promise.resolve({
          ok: true,
          offline: true
        });
      }
      // Only show the new switch once the board took it.
      return apiCall("set_switch_codes", Array.from(selectedKeys), arg).then(r => {
        if (r && r.ok) setSwitchId(id);else if (!(r && r.unsupported)) pushNotice(`Switch profile not written: ${r && r.error || "no reply"}`);
        return r;
      });
    };

    // Effect zones (Custom mode): a group of keys running their own effect.
    const addZone = () => {
      const codes = Array.from(selectedKeys);
      if (!codes.length) return;
      setZones(zs => [...zs, {
        id: Date.now(),
        codes,
        mode: "twinkle",
        colors: ["#ff1f5a", "#00f5ff"],
        speed: 60
      }]);
    };
    const updateZone = (id, patch) => setZones(zs => zs.map(z => z.id === id ? {
      ...z,
      ...patch
    } : z));
    const removeZone = id => setZones(zs => zs.filter(z => z.id !== id));
    const handleSocdApply = profiles => {
      const pairs = socdPairsFrom(profiles);
      // No complete pair = clear: the keyboard keeps its pairs in flash, so
      // skipping the call (as before) left the old pairs active on the board.
      return apiCall("set_socd", pairs).then(r => {
        if (!(r && r.ok) && !(r && r.unsupported)) pushNotice(`SOCD not written: ${r && r.error || "no reply"}`);
        return r;
      });
    };

    // ---- game auto-switch (games.py) ------------------------------------------
    // Python detects games and decides, debounced 5 s, which profile should be
    // active; games_status().switch carries that decision with a sequence
    // number. We poll it (WebView2 timers keep full rate while hidden: see
    // app_web.main), switch the profile exactly like the profile menu (the
    // lighting effects below then re-send), and hand the profile's actuation /
    // RT / SOCD to apply_profile_to_board, which skips anything the board
    // already holds and defers the write while the board is offline.
    // games_sync reports the active profile and the newest switch handled, so
    // Python can tell a manual switch (no revert) from its own.
    const gameSeqRef = useRef(0);
    const activeIdRef = useRef(activeId);
    activeIdRef.current = activeId;
    const profilesRef = useRef(profiles);
    profilesRef.current = profiles;
    const switchProfileRef = useRef(null);
    switchProfileRef.current = switchProfile;
    const [actReadNonce, setActReadNonce] = useState(0); // bump = re-read actuation
    // The latest games_status() for the Dashboard (same 2 s poll, no second
    // loop). Only the fields it shows; deduped so an unchanged poll costs no render.
    const [gamesInfo, setGamesInfo] = useState(null);
    const profileListKey = JSON.stringify(profiles.map(p => [p.id, p.name || ""]));
    const gameSync = (active, seq) => apiCall("games_sync", {
      activeProfile: active,
      handledSeq: seq,
      profiles: profilesRef.current.map(p => ({
        id: p.id,
        name: p.name || ""
      }))
    });
    useEffect(() => {
      if (hydrated) gameSync(activeId, gameSeqRef.current);
    }, [hydrated, activeId, profileListKey]);
    useEffect(() => {
      if (!hydrated) return;
      let alive = true,
        busy = false;
      const applyGameSwitch = async sw => {
        const p = profilesRef.current.find(x => x.id === sw.profileId);
        if (p && p.id !== activeIdRef.current && switchProfileRef.current) switchProfileRef.current(p.id);
        await gameSync(p ? p.id : activeIdRef.current, sw.seq);
        if (!p) return;
        const r = await apiCall("apply_profile_to_board", profileBoardSpec(p.state));
        if (r && r.ok && r.actuation === "written") setActReadNonce(n => n + 1);else if (r && r.ok === false && !r.unsupported) pushNotice(`Game profile not applied to the keyboard: ${r.error || "no reply"}`);
      };
      const tick = async () => {
        if (!alive || busy) return;
        busy = true;
        try {
          const s = await apiCall("games_status");
          if (alive && s && s.ok) {
            const view = {
              available: !!s.available,
              autoSwitch: !!s.autoSwitch,
              active: s.active || null,
              foreground: s.foreground || null,
              detected: Array.isArray(s.detected) ? s.detected : []
            };
            setGamesInfo(prev => sameJson(prev, view) ? prev : view);
          }
          const sw = s && s.ok ? s.switch : null;
          if (alive && sw && sw.seq > gameSeqRef.current) {
            gameSeqRef.current = sw.seq;
            await applyGameSwitch(sw);
          }
        } catch {}
        busy = false;
      };
      tick();
      const id = setInterval(tick, 2000);
      return () => {
        alive = false;
        clearInterval(id);
      };
    }, [hydrated]);

    /* ===== HID bridge: effects (push state to the board) ===== */
    // Persist the auto-connect preference.
    useEffect(() => {
      try {
        localStorage.setItem("aether-autoconnect", autoConnect ? "1" : "0");
      } catch {}
    }, [autoConnect]);

    // ---- tray "mini mode" bridge --------------------------------------------
    // The tray panel (tray.py) never touches the board itself: it sets
    // `pattern`/`speed` HERE through window.__aetherTraySet, so the same
    // per-board dispatch + settings persistence run as for a click in the
    // Lighting tab — and it reads state back from Api.tray_sync, which we push
    // whenever anything it shows changes (the effect list is the exact grid the
    // Lighting tab offers for the active board).
    useEffect(() => {
      window.__aetherTraySet = patch => {
        if (!patch) return;
        if (typeof patch.pattern === "string") setPattern(patch.pattern);
        if (patch.speed != null && Number.isFinite(Number(patch.speed))) setSpeed(Math.max(0, Math.min(100, Math.round(Number(patch.speed)))));
      };
      return () => {
        delete window.__aetherTraySet;
      };
    }, []);
    useEffect(() => {
      const bl = board && board.lighting || null;
      const LB = window.AetherWorkspaces && window.AetherWorkspaces.LIGHTING_BOARD;
      const grid = LB && LB.modeGridFor ? LB.modeGridFor(bl) : [];
      apiCall("tray_sync", {
        pattern,
        speed,
        connected: !!connected,
        board: board && board.name || null,
        effects: grid.map(m => ({
          id: m.id,
          label: m.label,
          icon: m.icon || ""
        }))
      });
      // `board` by slug, not identity: the 5 s roster poll rebuilds the object.
    }, [pattern, speed, connected, board && board.slug]);

    // One-shot auto-connect on launch, only if the user opted in. Fires once,
    // after hydration resolves `autoConnect` from settings.json, so a persisted
    // preference is honored. Guarded by a ref so it never fires twice.
    const didAuto = useRef(false);
    useEffect(() => {
      if (!hydrated || didAuto.current) return;
      didAuto.current = true;
      if (autoConnect && !connected) togglePair();
    }, [hydrated]);

    // Auto-reconnect watchdog: while Auto is on, poll the real device state and
    // (re)connect whenever the board appears — covers unplug/replug, not just
    // launch. Uses refs so the long-lived interval never reads stale state.
    //
    // status() PROVES the link (Api._probe_link: a recent reply or a heartbeat
    // probe), so a board that re-enumerated under a stale handle (Poll Rate
    // change, replug) now reads as disconnected and is reconnected here. The
    // false -> true flip of `connected` is what re-sends the current lighting
    // effect (both lighting effects below depend on `connected`) and re-opens
    // Travel Test; the backend restores the live reader and gamepad capture.
    // With Auto off the watchdog still reports a lost link (Linked -> Offline)
    // while connected, but never reconnects on its own.
    const connectedRef = useRef(connected);
    connectedRef.current = connected;
    const connectingRef = useRef(connecting);
    connectingRef.current = connecting;
    useEffect(() => {
      if (!hydrated) return;
      let alive = true,
        busy = false;
      const tick = async () => {
        if (!alive || busy || connectingRef.current || restartingRef.current) return;
        if (!autoConnect && !connectedRef.current) return; // nothing to watch
        busy = true;
        try {
          const s = await apiCall("status");
          const isOpen = !!(s && s.connected);
          if (s && s.restarting) {
            busy = false;
            return;
          } // set_poll owns the link
          if (isOpen) {
            if (!connectedRef.current) setConnected(true);
          } else {
            if (connectedRef.current) {
              setConnected(false);
              setLiveDepths(null);
            }
            if (autoConnect) {
              const r = await apiCall("connect");
              if (alive && r && r.ok) setConnected(true);
            }
          }
        } catch {}
        busy = false;
      };
      const id = setInterval(tick, 2500);
      return () => {
        alive = false;
        clearInterval(id);
      };
    }, [hydrated, autoConnect]);

    // Lighting. ALL animated effects run on the HOST per-key engine so their
    // behaviour is consistent and matches the names (auto Ripple/Cross/Fireworks,
    // distinct Striation, directional flow, etc.) regardless of color count.
    // Only Static and Full-RGB use the firmware mode. `section` is intentionally
    // NOT a dependency: switching tabs never re-sends.
    //
    // PER-BOARD DISPATCH: the firmware-vs-host decision and every byte of the
    // resulting call are built by buildLightCalls (workspaces/lighting.jsx, one
    // source of truth shared with the verification harness) from THE ACTIVE
    // BOARD's registry mode table — never from the hardcoded Win60 MODE_BYTE
    // table, whose `?? 0` fallback meant LIGHTS OFF on the MINI 60 HE PRO.
    // When there is no board mode table at all (no bridge / board fetch failed)
    // buildLightCalls returns null and the legacy branch below runs — exactly
    // today's shipped code path, byte for byte.
    //
    // `board` is read through a ref and keyed by slug so the 5s roster poll
    // (which rebuilds the object identity) never re-sends lighting; a genuine
    // board switch (slug change) re-resolves and re-sends once.
    const boardRef = useRef(null);
    boardRef.current = board;
    const boardSlug = board && board.slug || null;
    const lightTimer = useRef(null);
    useEffect(() => {
      if (!connected) return;
      if (pattern === "custom") return; // custom effect (below) owns the engine
      clearTimeout(lightTimer.current);
      lightTimer.current = setTimeout(() => {
        // Unified brightness: do NOT pre-scale the bg by bgBright here. The host
        // engine applies the main `brightness` to both fg and bg equally, so any
        // pre-scaling here would make the bg dimmer than the effect colors by
        // exactly the bgBright ratio (the two used to fight).
        const bgScaled = hexToRgbArr(bgColor);
        const bl = boardRef.current && boardRef.current.lighting || null;
        const LB = window.AetherWorkspaces && window.AetherWorkspaces.LIGHTING_BOARD;
        const built = LB && LB.buildLightCalls ? LB.buildLightCalls(bl, {
          pattern,
          power,
          fullColor,
          colors,
          bgColor,
          brightness,
          speed,
          direction,
          striOrient
        }) : null;
        if (built) {
          // Sequential, not forEach: pywebview dispatches each bridge call on
          // its own thread, so ["stop_multicolor", "set_light"] fired together
          // can land as set_light THEN stop — the engine's last frame overwrites
          // the static colour and the board is left on stale Custom pixels.
          callSeq(built.calls);
          // Honest fallback: the selected mode exists on neither this board's
          // firmware nor the host engine — static was shown instead of silently
          // sending a byte that may mean OFF. Same notice pipe as the backend's
          // {unsupported:true} results.
          if (built.notice) {
            const msg = built.notice;
            const id = Date.now() + Math.random();
            setBoardNotices(ns => ns.some(n => n.msg === msg) ? ns : [...ns.slice(-3), {
              id,
              feature: "lighting",
              msg
            }]);
            setTimeout(() => setBoardNotices(ns => ns.filter(n => n.id !== id)), 6000);
          }
          return;
        }
        // Legacy path (no board mode table): today's shipped Win60-era code.
        // Animated effects run on the HOST per-key engine so they can show the
        // full multi-color palette (firmware effects only hold one fg+bg). Only
        // Static and Full-RGB use the firmware mode directly.
        const useHost = power && !fullColor && pattern !== "static";
        if (useHost) {
          apiCall("start_multicolor", pattern, colors.map(hexToRgbArr), bgScaled, brightness, speed, direction, striOrient);
        } else {
          const [r, g, b] = hexToRgbArr(colors[0] || "#ffffff");
          const [br, bg, bb] = bgScaled;
          callSeq([["stop_multicolor"], ["set_light", MODE_BYTE[pattern] ?? 0, r, g, b, briByte(brightness), spdByte(speed), br, bg, bb, direction, power, fullColor ? 1 : 0]]);
        }
      }, 70);
      return () => clearTimeout(lightTimer.current);
    }, [connected, pattern, colors, bgColor, brightness, speed, power, fullColor, direction, bgBright, striOrient, lightNonce, calibrating, boardSlug]);

    // Custom mode: effect zones if any are defined (each key group runs its own
    // animated effect), otherwise static per-key colors.
    useEffect(() => {
      if (!connected || pattern !== "custom") return;
      if (zones.length) {
        // Unified brightness: do NOT pre-scale the bg by bgBright here. The host
        // engine applies the main `brightness` to both fg and bg equally, so any
        // pre-scaling here would make the bg dimmer than the effect colors by
        // exactly the bgBright ratio (the two used to fight).
        const bgScaled = hexToRgbArr(bgColor);
        apiCall("start_zones", zones.map(z => ({
          codes: z.codes,
          mode: z.mode,
          colors: (z.colors || []).map(hexToRgbArr),
          bg: bgScaled,
          // keys outside zones + zone backdrops use it
          brightness,
          speed: z.speed != null ? z.speed : speed,
          direction
        })));
      } else {
        const map = {};
        Object.entries(perKeyColors || {}).forEach(([code, hex]) => {
          map[code] = hexToRgbArr(hex);
        });
        // Brightness/speed steps on THIS board's scale (Win60: 4 == the default,
        // so its bytes are unchanged; MINI 60 HE PRO: 5).
        const bl = boardRef.current && boardRef.current.lighting || null;
        // Ordered: the engine must be stopped BEFORE the per-key table lands.
        callSeq([["stop_multicolor"], ["set_custom_colors", map, briByte(brightness, bl && bl.brightnessMax || 4), spdByte(speed, bl && bl.speedMax || 4)]]);
      }
    }, [connected, pattern, perKeyColors, brightness, speed, zones, direction, bgColor, bgBright, lightNonce, calibrating, boardSlug]);

    // Actuation / Rapid Trigger: EXPLICIT apply only.
    //
    // Earlier versions streamed slider changes to the device on every selection
    // or value change. That stream-on-change model had a fatal UX failure: the
    // global `selectedKeys` set leaks across tabs (Lighting "Select All" stays
    // selected when you enter Actuation), so the very first slider movement
    // would silently push the new travel to every key. Worse, debouncing only
    // hides the symptom — by the time the user notices the slider has moved
    // off where they want, the firmware has already committed the write to a
    // selection they didn't realise was active.
    //
    // The driver-style fix is the one the user expected all along: select keys,
    // pick values, click Apply. The slider value is local React state until
    // they hit Apply, at which point we write to EXACTLY the selection shown in
    // the badge ("N selected"). Nothing else can race the write.
    // Read every key's stored actuation back from the firmware, normalise it to
    // {code: mm}, and stash it on JS state so the board can render per-key.
    const refreshPerKeyActuation = async () => {
      if (!connected) return;
      const r = await apiCall("verify_actuation", []);
      if (!r || r.ok === false || !r.actuation_mm) return;
      setPerKeyActuation(r.actuation_mm);
      if (r.trigger) setPerKeyTrigger(r.trigger);
    };
    // On connect, snapshot per-key actuation once so the board reflects reality
    // before the user touches anything.
    // A game profile that rewrote actuation re-reads it too (actReadNonce).
    useEffect(() => {
      if (connected) refreshPerKeyActuation();
    }, [connected, actReadNonce]);

    // Returns the backend result so the widget only confirms a real write.
    // The board view is then drawn from the FIRMWARE's read-back of the keys
    // (the whole-board sweep is ~0.12 s on the WIN 60 HE), never from the
    // values we asked for: an "ok" from a write that went nowhere used to
    // paint numbers the keyboard never stored.
    //
    // writeActuation is that one path (write, then firmware read-back) for
    // every caller: the Actuation Apply button and Analytics' "Apply
    // suggestion" (roadmap Phase 4), which passes the key's own trigger mode
    // and RT pair so a rapid-trigger key stays rapid-trigger.
    const writeActuation = async (codes, travel, mode, rtP, rtR) => {
      if (!connected) return {
        ok: false,
        error: "not connected"
      };
      if (!codes || codes.length === 0) return {
        ok: false,
        error: "no keys selected"
      };
      const r = await apiCall("set_trigger_codes", codes, travel, mode ? rtP : 0, mode ? rtR : 0, mode);
      if (!(r && r.ok)) {
        if (!(r && r.unsupported)) pushNotice(`Actuation not written: ${r && r.error || "no reply"}`);
        return r || {
          ok: false,
          error: "no reply"
        };
      }
      const v = await apiCall("verify_actuation", codes);
      if (v && v.ok && v.actuation_mm) {
        setPerKeyActuation(prev => ({
          ...prev,
          ...v.actuation_mm
        }));
        if (v.trigger) setPerKeyTrigger(prev => ({
          ...prev,
          ...v.trigger
        }));
        const missing = codes.filter(c => v.actuation_mm[c] == null);
        const off = codes.filter(c => v.actuation_mm[c] != null && Math.abs(v.actuation_mm[c] - travel) > 0.006);
        if (missing.length || off.length) pushNotice(`Read-back differs from what was written on ${missing.length + off.length} key(s)` + (off.length ? ` (e.g. ${off[0]}: ${v.actuation_mm[off[0]].toFixed(2)} mm)` : ""), {
          label: "Check"
        });
        return {
          ...r,
          readback: v.actuation_mm
        };
      }
      pushNotice("Actuation written, but the read-back failed: the board view may be stale", {
        label: "Check"
      });
      return {
        ...r,
        readback: null
      };
    };
    const applyActuation = () => writeActuation(Array.from(selectedKeys), actuation, rtEnabled ? 13 : 0, rtPress, rtRelease);
    // Analytics auto-tune: an explicit click only, never automatic.
    const applyTuneSuggestion = s => {
      if (!s || !Array.isArray(s.codes) || typeof s.suggested_mm !== "number") return Promise.resolve({
        ok: false,
        error: "no suggestion"
      });
      return writeActuation(s.codes, s.suggested_mm, s.mode || 0, s.rt_press_mm || 0, s.rt_release_mm || 0);
    };
    const applyDeadband = async () => {
      if (!connected) return {
        ok: false,
        error: "not connected"
      };
      const codes = Array.from(selectedKeys);
      const globalScope = !!(board && board.actuation && board.actuation.deadzoneScope === "global");
      if (codes.length === 0 && !globalScope) return {
        ok: false,
        error: "no keys selected"
      };
      const r = await apiCall("set_deadband_codes", codes, deadTop, deadBottom);
      if (!(r && r.ok) && !(r && r.unsupported)) pushNotice(`Dead band not written: ${r && r.error || "no reply"}`);
      return r || {
        ok: false,
        error: "no reply"
      };
    };

    // Travel Test: stream live analog depth for ALL keys (so any keypress shows,
    // not just the selected ones) and mirror it onto the on-screen board.
    // The Dashboard's "Live depth" hero holds the same stream through liveView
    // (one loop, one "analog" reader owner); it drops the hold when it leaves
    // that mode or unmounts, and the reader closes once nobody wants it.
    const [liveView, setLiveView] = useState(false);
    const liveWanted = travelTest || liveView;
    useEffect(() => {
      if (!connected || !liveWanted) {
        if (connected) apiCall("close_analog");
        setLiveDepths(null);
        return;
      }
      apiCall("open_analog_codes", []); // [] = all keys
      let alive = true,
        inflight = false;
      const id = setInterval(() => {
        // Hidden window: nobody can see the board, so don't serialise ~60 key
        // depths over the bridge 30x/s. `inflight` stops ticks queueing up
        // behind a slow bridge round-trip (WebView2 can stall for tens of ms).
        if (document.hidden || inflight) return;
        inflight = true;
        apiCall("read_live").then(d => {
          inflight = false;
          if (alive && d && typeof d === "object" && !(d.ok === false)) {
            setLiveDepths(prev => JSON.stringify(prev) === JSON.stringify(d) ? prev : d);
          }
        }).catch(() => {
          inflight = false;
        });
      }, 33); // ~30fps — smooth enough for visual depth, doesn't starve the lighting stream
      return () => {
        alive = false;
        clearInterval(id);
      };
    }, [connected, liveWanted]);

    // Calibration: the firmware reports each key the moment it's calibrated. Poll
    // those codes and mark them — they light up green both on screen and (driven by
    // Python) on the physical board. Lighting is killed on the Python side at start.
    useEffect(() => {
      if (!connected || !calibrating) return;
      let alive = true;
      let lastCount = 0,
        lastChange = Date.now();
      const finish = () => {
        if (!alive) return;
        alive = false;
        clearInterval(id);
        handleCalibrate(false);
      };
      const id = setInterval(() => {
        apiCall("read_calibrated").then(r => {
          if (!alive || !r || r.ok === false || !Array.isArray(r.codes)) return;
          setCalibratedKeys(prev => {
            if (r.codes.length === prev.size && r.codes.every(c => prev.has(c))) return prev;
            return new Set(r.codes);
          });
          if (r.codes.length !== lastCount) {
            lastCount = r.codes.length;
            lastChange = Date.now();
          }
          // Auto-finish: firmware "done" signal, OR no new key calibrated for 3s
          // after at least one was (so you're never stuck waiting on the button).
          if (r.aborted) {
            pushNotice(`Calibration stopped: ${r.aborted}. Start it again.`);
            return finish();
          }
          if (r.done) return finish();
          if (lastCount > 0 && Date.now() - lastChange > 3000) return finish();
        });
      }, 80);
      return () => {
        alive = false;
        clearInterval(id);
      };
    }, [connected, calibrating]);

    // Mirror the live host effect onto the IN-APP keyboard: poll the current frame
    // while on the Lighting tab and paint each key with its real animated color.
    // The engine produces frames at effects.FPS (60) — the previous 50ms (~20fps)
    // poll showed only every third frame, which read as choppy. Poll at the
    // engine's rate (~16ms) so the on-screen keyboard is as smooth as the effect
    // actually runs. This does NOT starve the board stream the old comment warned
    // about: get_light_frame just returns the engine's last_frame (a cheap dict
    // read, microseconds of GIL), and the engine spends its time in cmd-9 HID
    // writes — I/O that releases the GIL — so the extra polls have room. The
    // dedupe below skips a re-render whenever the frame hasn't changed, so a
    // board capped below 60fps (its engine produces frames slower) costs nothing.
    //
    // A board that declares `lighting.hostEngineMaxFps` (MINI 60 HE PRO: 28)
    // produces frames no faster than that, so polling it at 60 Hz would just
    // fetch the same frame twice; poll at the engine's actual rate instead.
    const mirrorFps = Math.max(1, Math.min(60, board && board.lighting && +board.lighting.hostEngineMaxFps || 60));
    const MIRROR_MS = Math.round(1000 / mirrorFps); // keep in step with effects.FPS
    useEffect(() => {
      if (!connected || section !== "lighting") {
        setLightFrame(null);
        return;
      }
      let alive = true,
        inflight = false;
      const id = setInterval(() => {
        if (inflight) return; // don't queue behind a slow bridge call
        if (document.hidden) return; // nothing to mirror to while minimised
        inflight = true;
        apiCall("get_light_frame").then(f => {
          inflight = false;
          if (!alive) return;
          const valid = f && typeof f === "object" && !(f.ok === false) && Object.keys(f).length ? f : null;
          setLightFrame(prev => JSON.stringify(prev) === JSON.stringify(valid) ? prev : valid);
        }).catch(() => {
          inflight = false;
        });
      }, MIRROR_MS);
      return () => {
        alive = false;
        clearInterval(id);
      };
    }, [connected, section, MIRROR_MS]);

    // Deepest currently-pressed key, for the switch-cutaway animation.
    const liveMax = useMemo(() => {
      if (!liveDepths) return 0;
      let m = 0;
      for (const k in liveDepths) {
        const v = +liveDepths[k] || 0;
        if (v > m) m = v;
      }
      return m;
    }, [liveDepths]);

    // Live effect colors for the in-app keyboard (overrides the static preview).
    const ledMapLive = useMemo(() => {
      if (!lightFrame) return null;
      const m = {};
      for (const code in lightFrame) m[code] = rgbToHex(lightFrame[code]);
      return m;
    }, [lightFrame]);

    // Hero badge & breadcrumb vary by section
    const breadcrumb = useMemo(() => {
      const profName = (profiles.find(p => p.id === activeId) || {}).name || "Profile";
      const secName = NAV.find(n => n.id === section)?.label || "";
      return `${profName} · ${secName}`;
    }, [profiles, activeId, section]);
    const heroBadge = section === "actuation" ? /*#__PURE__*/React.createElement("div", {
      className: "flex items-center gap-2"
    }, /*#__PURE__*/React.createElement(Stat, {
      label: "Actuation",
      value: `${actuation.toFixed(2)}mm`
    }), /*#__PURE__*/React.createElement(Stat, {
      label: "Polling",
      value: `${polling}KHz`
    }), /*#__PURE__*/React.createElement(Stat, {
      label: "Selected",
      value: `${selectedKeys.size}`
    })) : section === "lighting" ? /*#__PURE__*/React.createElement("div", {
      className: "flex items-center gap-2"
    }, /*#__PURE__*/React.createElement(Stat, {
      label: "Mode",
      value: pattern
    }), /*#__PURE__*/React.createElement(Stat, {
      label: "Brightness",
      value: `${Math.round(brightness)}%`
    }), /*#__PURE__*/React.createElement(Stat, {
      label: "Colors",
      value: `${colors.length}`
    })) : section === "socd" ? /*#__PURE__*/React.createElement("div", {
      className: "flex items-center gap-2"
    }, /*#__PURE__*/React.createElement(Stat, {
      label: "Pairs",
      value: `${socdProfiles.filter(p => p.k1 && p.k2).length}`
    })) : section === "keymap" ? /*#__PURE__*/React.createElement("div", {
      className: "flex items-center gap-2 p-1 rounded-xl border border-[var(--line)] bg-white/[0.02]"
    }, ["default", "fn"].map(l => /*#__PURE__*/React.createElement("button", {
      key: l,
      onClick: () => setLayer(l),
      className: `px-3 h-7 rounded-lg font-display text-[11px] uppercase tracking-[0.16em] transition-all
                      ${layer === l ? "bg-[var(--accent)] text-[var(--accent-fg)] shadow-[0_0_14px_var(--accent-glow)]" : "text-[var(--text-dim)] hover:text-[var(--text)]"}`
    }, l === "default" ? "Default Layer" : "Fn Layer"))) : null;
    const leftSlot = section === "actuation" ? /*#__PURE__*/React.createElement(ActuationToolbar, {
      onSelectAll: () => {
        const all = new Set(window.AetherKeyboard.KB_ROWS.flat().map(([_, __, c]) => c));
        setSelectedKeys(all);
      },
      onSelectInvert: () => {
        const all = window.AetherKeyboard.KB_ROWS.flat().map(([_, __, c]) => c);
        setSelectedKeys(prev => new Set(all.filter(c => !prev.has(c))));
      },
      onDeselectAll: () => setSelectedKeys(new Set()),
      onResetTrigger: () => {
        setActuation(1.70);
        setRtPress(0.05);
        setRtRelease(0.05);
      }
    }) : null;

    // Selection helpers (were the ActuationToolbar / lighting select-all actions).
    const selectAllKeys = () => {
      const all = new Set(window.AetherKeyboard.KB_ROWS.flat().map(([_, __, c]) => c));
      setSelectedKeys(all);
    };
    const selectInvertKeys = () => {
      const all = window.AetherKeyboard.KB_ROWS.flat().map(([_, __, c]) => c);
      setSelectedKeys(prev => new Set(all.filter(c => !prev.has(c))));
    };
    const deselectAllKeys = () => setSelectedKeys(new Set());
    const resetTrigger = () => {
      setActuation(1.70);
      setRtPress(0.05);
      setRtRelease(0.05);
    };
    const remapSelected = label => {
      const hid = HID_BY_LABEL[label];
      if (connected && hid != null && selectedKeys.size) apiCall("set_remap", Array.from(selectedKeys), hid);
    };
    const resetRemapSelected = () => {
      if (connected && selectedKeys.size) apiCall("reset_remap", Array.from(selectedKeys));
    };

    /* ============================================================
       ctx — the single object every workspace widget reads from. Carries ALL
       existing state + handlers (no new backend). Section files (ACTUATION_WIDGETS
       etc.) call only ctx.* — this is the LOCKED contract for parallel waves.
       ============================================================ */
    const ctx = {
      // bridge + connection
      apiCall,
      connected,
      connecting,
      togglePair,
      autoConnect,
      setAutoConnect,
      // profiles / persistence
      profiles,
      activeId,
      switchProfile,
      renameProfile,
      addProfile,
      duplicateProfile,
      deleteProfile,
      applyState,
      collectState,
      activeProfileName: (profiles.find(p => p.id === activeId) || {}).name || "Profile",
      // theme
      theme,
      setTheme,
      themeOpen,
      setThemeOpen,
      setWizardOpen,
      setSubmitOpen,
      // section
      section,
      setSection,
      // key selection (shared across workspaces)
      selectedKeys,
      setSelectedKeys,
      selectedKey,
      selectAllKeys,
      selectInvertKeys,
      deselectAllKeys,
      // actuation / rapid trigger
      actuation,
      setActuation,
      rtPress,
      setRtPress,
      rtRelease,
      setRtRelease,
      rtEnabled,
      setRtEnabled,
      resetTrigger,
      applyActuation,
      applyDeadband,
      refreshPerKeyActuation,
      perKeyActuation,
      perKeyTrigger,
      writeActuation,
      applyTuneSuggestion,
      deadTop,
      setDeadTop,
      deadBottom,
      setDeadBottom,
      switchId,
      handlePickSwitch,
      polling,
      handleSetPolling,
      pollRestarting,
      // travel test + calibration telemetry
      travelTest,
      setTravelTest,
      liveDepths,
      liveMax,
      liveView,
      setLiveView,
      calibrating,
      handleCalibrate,
      calibratedKeys,
      // keymap
      layer,
      setLayer,
      HID_BY_LABEL,
      remapSelected,
      resetRemapSelected,
      // lighting
      colors,
      setColors,
      bgColor,
      setBgColor,
      perKeyColors,
      setPerKeyColors,
      pattern,
      setPattern,
      brightness,
      setBrightness,
      speed,
      setSpeed,
      power,
      setPower,
      fullColor,
      setFullColor,
      direction,
      setDirection,
      striOrient,
      setStriOrient,
      bgBright,
      setBgBright,
      zones,
      addZone,
      updateZone,
      removeZone,
      ledMap,
      ledMapLive,
      // socd
      handleSocdApply,
      socdProfiles,
      setSocdProfiles,
      socdActive,
      setSocdActive,
      // gamepad
      gamepadOn,
      handleGamepadToggle,
      gamepadMap,
      handleGamepadMapApply,
      DEFAULT_PAD_MAP,
      gamepadError,
      handleInstallVigem,
      // games (Dashboard tile): latest games_status() view, null until polled
      games: gamesInfo,
      // board awareness — same object as the React BoardContext value; workspaces
      // may read either ctx.board or window.AetherBoard.useBoard(). Contract in
      // components/board-context.jsx. null only if board-context.jsx failed to load.
      board: boardCtx
    };

    // The whole existing tree, unchanged — board-awareness overlays are appended
    // after <main> and the tree is (optionally) wrapped in the BoardContext
    // provider below.
    // Capability-gated tabs: filter the section list per board, and if the
    // open section just became unavailable (board switch / first board data)
    // fall back to the (ungated) Dashboard rather than an orphaned workspace.
    // The Gamepad tab is also hidden where the PLATFORM cannot provide a pad
    // (macOS). padSupported null = not yet known: keep the tab, so the nav does
    // not reflow on the platforms that do support it. A saved section:"gamepad"
    // from another machine falls back the same way as a capability-gated tab.
    const padHidden = id => id === "gamepad" && padSupported === false;
    const sectionDefs = useMemo(() => SECTION_DEFS.filter(sdef => sectionAllowed(sdef.id, board) && !padHidden(sdef.id)), [board, padSupported]);
    useEffect(() => {
      if (!sectionAllowed(section, board) || padHidden(section)) setSection("dashboard");
    }, [section, board, padSupported]);
    const tree = /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(DesktopTopBar, {
      sections: sectionDefs,
      active: section,
      onSelect: setSection,
      connected: connected,
      connecting: connecting,
      onTogglePair: togglePair,
      autoConnect: autoConnect,
      setAutoConnect: setAutoConnect,
      onOpenSettings: () => setSection("settings"),
      zoom: uiZoom,
      setZoom: setUiZoom
    }), /*#__PURE__*/React.createElement("main", {
      id: "desktop-main",
      className: "desktop-main"
    }, section === "dashboard" && DashboardPage ? /*#__PURE__*/React.createElement("div", {
      className: "workspace",
      "data-section": "dashboard",
      style: {
        paddingBottom: 0
      }
    }, /*#__PURE__*/React.createElement(DashboardPage, ctx)) : /*#__PURE__*/React.createElement(Workspace, {
      section: section,
      widgets: WIDGETS[section] || [],
      ctx: ctx
    })), BoardPicker && /*#__PURE__*/React.createElement(BoardPicker, {
      roster: boardRoster,
      active: board,
      switching: boardSwitching,
      onSelect: selectBoard
    }), UnsupportedNotices && /*#__PURE__*/React.createElement(UnsupportedNotices, {
      notices: boardNotices,
      onDismiss: dismissBoardNotice
    }), /*#__PURE__*/React.createElement(ThemePopup, {
      open: themeOpen,
      onClose: () => setThemeOpen(false),
      theme: theme,
      setTheme: setTheme
    }), SetupWizard && /*#__PURE__*/React.createElement(SetupWizard, {
      open: wizardOpen,
      onClose: closeWizard,
      ctx: ctx
    }), BoardSubmit && /*#__PURE__*/React.createElement(BoardSubmit, {
      open: submitOpen,
      onClose: () => setSubmitOpen(false)
    }), /*#__PURE__*/React.createElement(UpdateGate, {
      gate: updGate,
      onChoose: chooseAutoUpdate,
      onDismiss: dismissUpdate,
      onRetry: retryUpdate
    }));

    // Provide the capability context for the next wave of workspaces. When the
    // context module is missing the tree renders bare — identical to before.
    return BoardContext && boardCtx ? /*#__PURE__*/React.createElement(BoardContext.Provider, {
      value: boardCtx
    }, tree) : tree;
  }
  const Stat = ({
    label,
    value
  }) => /*#__PURE__*/React.createElement("div", {
    className: "flex items-baseline gap-1.5 px-3 py-1.5 rounded-xl border border-[var(--line)] bg-white/[0.02]"
  }, /*#__PURE__*/React.createElement("span", {
    className: "font-mono text-[9px] uppercase tracking-[0.22em] text-[var(--text-faint)]"
  }, label), /*#__PURE__*/React.createElement("span", {
    className: "font-mono text-[12px] text-[var(--text)]"
  }, value));

  /* BOOG75-specific workspace: the two wire values are not Aether's usual
     three-distance trigger model. Mount only for the dedicated native launcher. */
  // A foreground-only event tester. It observes OS/browser key events, never
  // sends keyboard events, never reads USB, and never stores typed text.
  const BOOG75_RU = {
    "Mode changes require an initialized empty Advanced Keys journal": "Включать и выключать Rapid Trigger можно, только когда нет расширенных клавиш (Mod Tap, DKS, SOCD и других). Уберите их на экране «Расширенные клавиши».",
    "Remove or recover managed Advanced Bindings before changing performance or keymap. After a firmware reset, use Resync after firmware in Advanced Keys.": "Мешают расширенные клавиши (Mod Tap, DKS, SOCD и другие). Уберите их на экране «Расширенные клавиши». После перепрошивки нажмите там «Сверить после прошивки».",
    "Hardware map or trigger table differs from journal; no write": "Назначения в клавиатуре не такие, как в журнале программы, поэтому ничего не записано. Нажмите «Сверить после прошивки».",
    "Recover interrupted operation first": "Сначала завершите прерванную операцию на экране «Расширенные клавиши».",
    "Advanced Keys in the keyboard differ from the local journal. After a firmware reset, use Resync after firmware in Advanced Keys.": "Расширенные клавиши в клавиатуре не такие, как в журнале программы. После перепрошивки нажмите «Сверить после прошивки» на экране «Расширенные клавиши».",
    "The selected keys have Mod Tap, DKS or Toggle Key. Change them on the Advanced Keys screen.": "На выбранных клавишах Mod Tap, DKS или Toggle Key. Меняйте их на экране «Расширенные клавиши».",
    "This firmware has no own points. Firmware R125 or newer is needed.": "Эта прошивка своего порога не умеет. Нужна прошивка R125 или новее.",
    "The keyboard did not take 0.1 mm. Firmware R126 or newer is needed for it, with R125 use 0.2 mm.": "Клавиатура не приняла 0,1 мм. Для него нужна прошивка R126 или новее, с R125 задайте 0,2 мм.",
    "The first press at 0.15 mm needs firmware R134.": "Для первого нажатия на 0,15 мм нужна прошивка R134.",
    "This setting needs firmware R134.": "Для этой настройки нужна прошивка R134.",
    "Expected exactly one BOOG75 vendor interface": "Клавиатура не найдена. Проверьте кабель.",
    "The keyboard is being updated: its boot loader is connected. Aether waits and touches nothing.": "Идёт обновление прошивки: подключён загрузчик клавиатуры. Aether ждёт и ничего не трогает.",
    "Aether has let the keyboard go for a firmware update. Press Continue on the firmware screen to use it again.": "Aether приостановил обмен с клавиатурой для обновления прошивки. Чтобы снова ею пользоваться, нажмите «Продолжить без прошивки».",
    "Press and Release are reset now. Put them back or leave them, then take a snapshot.": "Сейчас Press и Release сброшены. Сначала верните их или оставьте как есть, потом делайте снимок.",
    "Press and Release changed during the write; read the keyboard again": "Пока шла запись, Press и Release изменились. Прочитайте клавиатуру снова.",
    "This key has an Advanced Key. Remove it on the Advanced Keys screen first.": "На этой клавише расширенная функция. Сначала уберите её на экране «Расширенные клавиши».",
    "Key assignments changed during the write; read the keyboard again": "Пока шла запись, назначения изменились. Прочитайте клавиатуру снова.",
    "There is no snapshot to compare with": "Снимка нет, сравнивать не с чем.",
    "This is no firmware file": "Это не файл прошивки.",
    "Unknown firmware": "Такой прошивки в списке нет.",
    'Effects': 'Эффекты',
    'Key Depth': 'Глубина',
    "Hardware pair modes · experimental": "Аппаратные парные режимы · экспериментально",
    "Choose two physical keys": "Выберите две физические клавиши",
    "Hardware advanced modes": "Расширенные аппаратные режимы",
    "Advanced write verified. Test physical behavior.": "Запись проверена. Проверьте физическое поведение.",
    "Saved configuration verified. Test physical behavior.": "Сохранённая конфигурация восстановлена и проверена. Проверьте физическое поведение.",
    "One pair at a time. Protected keys are unavailable.": "Одна пара за раз. Защищённые клавиши недоступны.",
    "Select Key 1": "Выбрать клавишу 1",
    "Select Key 2": "Выбрать клавишу 2",
    "Swap keys": "Поменять местами",
    "Reset pair": "Сбросить пару",
    "Last input wins or choose a fixed priority.": "Приоритет последнего нажатия или фиксированный приоритет.",
    "Deeper pressed key wins.": "Приоритет глубже нажатой клавиши.",
    "Rappy Snappy A/D activation and removal were user-tested in 1.3.": "Включение и удаление Rappy Snappy A/D проверено пользователем в 1.3.",
    "Review Rappy Snappy": "Проверить Rappy Snappy",
    "Confirm Rappy Snappy": "Подтвердить Rappy Snappy",
    "Current Bindings": "Текущие назначения",
    "Draft binding": "Новое назначение",
    "No active local binding": "Нет активной локальной записи",
    "Binding command acknowledged. Verify physical behaviour.": "Команда подтверждена. Проверьте физическое поведение.",
    "Removal acknowledged and keymap verified. Test both keys independently.": "Удаление подтверждено, карта проверена. Проверьте обе клавиши независимо.",
    "Local binding journal read.": "Локальный журнал назначений прочитан.",
    "A/D and W/S with Last Input Priority and ALT ON were user-tested; other priorities remain unverified.": "Пользователь проверил A/D и W/S с приоритетом последнего нажатия и ALT ON; остальные приоритеты не проверены.",
    "Connect to display keyboard layout.": "Подключите клавиатуру для отображения раскладки.",
    "Click the test area and press the displayed keys. Only these keys are observed while focused. No logging or injection.": "Нажмите на область теста и используйте показанные клавиши. События отслеживаются только в фокусе, без записи в файл или эмуляции.",
    "Pair overlap:": "Перекрытие пары:",
    "No hardware state readback. One local pair only; clear scope is unknown.": "Чтение аппаратного состояния недоступно. Одна локальная пара; область очистки неизвестна.",
    'Keep current mode': 'Не менять',
    'RT Off': 'RT выключен',
    'RT On': 'RT включён',
    'Sensitivity': 'Press и Release',
    'Actuation Point': 'Точка нажатия',
    'Release Point': 'Точка отпускания',
    'Local profiles updated.': 'Локальные профили обновлены.',
    'Profile comparison complete. No settings written.': 'Сравнение закончено. Настройки не записывались.',
    'Profile comparison failed': 'Сравнить профили не удалось',
    'Profile preview ready. Nothing is written until you press “Apply profile”.': 'Профиль ещё не записан: нажмите «Применить профиль».',
    'Full profile applied and verified. Retest bindings.': 'Профиль применён и проверен. Проверьте назначения.',
    'Previous profile restored and verified.': 'Предыдущий профиль восстановлен и проверен.',
    'Full profile saved on this PC.': 'Полный профиль сохранён на этом ПК.',
    'Profile JSON is too large': 'JSON профиля слишком большой',
    'Another Advanced Key is on for this key. Switch that one off first.': 'Для этой клавиши уже включено другое назначение. Сначала выключите его.',
    'Only one pair can be on. Switch the other pair off first.': 'Включена может быть только одна пара. Сначала выключите другую.',
    'This key is reassigned on the Remap screen. Give it its usual symbol first.': 'Эта клавиша переназначена на экране «Переназначение». Сначала верните ей обычный символ.',
    'No more than 40 assignments can be switched off. Remove one first.': 'Выключенных назначений может быть не больше 40. Сначала удалите одно.',
    'JSON loaded locally. Review and import.': 'JSON открыт. Проверьте и импортируйте.',
    'Local binding journal read.': 'Журнал назначений прочитан.',
    'Managed operation complete; verify physical behavior.': 'Готово. Проверьте клавиши в работе.',
    'USB trace collected; copy the JSON below.': 'USB-журнал собран, скопируйте JSON ниже.',
    'Write Lock: hardware writes blocked. Check the keyboard in the stock configurator.': 'Блокировка записи. Проверьте клавиатуру в штатном конфигураторе.',
    'Priority of last input': 'Приоритет последнего нажатия',
    "Advanced Keys": "Расширенные клавиши",
    "Hardware SOCD · experimental": "Аппаратный SOCD · экспериментально",
    "One captured A/D pair only. No key injection.": "Только проверенная пара A/D. Без программной эмуляции.",
    "Local operation journal (not hardware state)": "Локальный журнал (не состояние устройства)",
    "Read local status": "Прочитать локальный статус",
    "Priority": "Приоритет",
    "Last Input Priority": "Последнее нажатие",
    "Absolute Priority — Key 1": "Приоритет первой клавиши",
    "Absolute Priority — Key 2": "Приоритет второй клавиши",
    "Neutral": "Нейтральный",
    "Alternative Fully Pressed Behaviour": "Обе клавиши при полном нажатии",
    "Source-derived option; physical test pending.": "Параметр из исходников; аппаратный тест ещё не выполнен.",
    "Review SOCD": "Проверить SOCD",
    "Review removal": "Проверить удаление",
    "Confirm SOCD": "Подтвердить SOCD",
    "Confirm removal": "Подтвердить удаление",
    "I checked that the stock configurator has no other advanced bindings and is now closed.": "Я проверил отсутствие других расширенных назначений в родном конфигураторе и закрыл его.",
    "No external binding changes since apply. I understand the scope of the stock clear command is not known.": "После записи внешних изменений не было. Я понимаю, что область действия команды очистки неизвестна.",
    "The device acknowledged the command; test physical behaviour separately.": "Устройство подтвердило команду; проверьте физическое поведение отдельно.",
    "No hardware slot readback. Do not mix with stock bindings or use in games that prohibit SOCD.": "Чтение аппаратных слотов недоступно. Не смешивайте с родными назначениями и не используйте в играх, запрещающих SOCD.",
    "Other advanced modes": "Другие расширенные режимы",
    "No local record": "Нет локальной записи",
    "Apply acknowledged": "Запись подтверждена ответом",
    "Removal acknowledged": "Удаление подтверждено ответом",
    "Uncertain — apply interrupted": "Неизвестно — запись прервана",
    "Uncertain — removal interrupted": "Неизвестно — удаление прервано",
    "Local SOCD journal read.": "Локальный журнал SOCD прочитан.",
    "SOCD command acknowledged. Verify physical A/D behaviour.": "Команда SOCD подтверждена. Проверьте физическое поведение A/D.",
    "Removal acknowledged and keymap verified. Test A/D independently.": "Удаление подтверждено, карта проверена. Проверьте независимость A/D.",
    "Read local status first.": "Сначала прочитайте локальный статус.",
    "Current binding · local record only": "Текущее назначение · только локальная запись",
    "Customize Theme": "Настройка темы",
    "Pick up to 4 colors — they'll cascade through the app, accents and lighting.": "Выберите до четырёх цветов интерфейса. Подсветка клавиатуры настраивается отдельно.",
    "Palette": "Палитра",
    "Background": "Фон",
    "Add": "Добавить",
    "Remove": "Удалить",
    "Solid": "Однотонный",
    "Gradient angle": "Угол градиента",
    "Presets": "Пресеты",
    "Use background image": "Использовать фоновое изображение",
    "Upload custom image": "Загрузить изображение",
    "Choose image": "Выбрать изображение",
    "Opacity": "Прозрачность",
    "Reset": "Сбросить",
    "Apply": "Применить",
    "Gradient": "Градиент",
    "stops": "цвета",
    "firmware": "прошивка",
    "protocol": "протокол",
    "mcu2": "MCU2",
    "mixed": "разные",
    "Color": "Цвет",
    "Remap physical": "Переназначить физическую клавишу",
    "Performance": "Чувствительность",
    "Testing Mode": "Режим тестирования",
    "Rapid Trigger": "Rapid Trigger",
    "Lighting": "Подсветка",
    "Profiles": "Профили",
    "Device": "Устройство",
    "Advanced": "Диагностика",
    "Settings": "Настройки",
    "Linked": "Подключено",
    "Offline": "Не подключено",
    "Working…": "Выполняется…",
    "Connect / Read": "Подключить / считать",
    "Connect your BOOG75 and click Read keyboard.": "Подключите BOOG75 и нажмите «Подключить / считать».",
    "Native Press / Release tuning · mode preserved": "Настройка Press / Release · режим сохраняется",
    "Per-key Press / Release · native BOOG75 protocol": "Press / Release для каждой клавиши · протокол BOOG75",
    "Observed": "Обнаружено",
    "Not observed": "Не обнаружено",
    "Unchanged": "Без изменений",
    "Invalid value": "Недопустимое значение",
    "FPS balanced": "FPS: баланс",
    "FPS sensitive": "FPS: высокая чувствительность",
    "Everyday": "Повседневный",
    "Baseline": "Исходный",
    "Responsive starting point for movement keys.": "Отзывчивые начальные настройки для клавиш движения.",
    "Very sensitive; accidental input is more likely.": "Очень высокая чувствительность; возможны случайные нажатия.",
    "More travel for deliberate input.": "Больший ход для осознанных нажатий.",
    "Matches the original captured settings on this board; not a factory reset.": "Исходные считанные параметры этой клавиатуры; не заводской сброс.",
    "Included in next write": "Будет записано",
    "Preserve current values": "Сохранить текущие значения",
    "Press unchanged": "Press без изменений",
    "Release unchanged": "Release без изменений",
    "Brightness": "Яркость",
    "Speed": "Скорость",
    "Active": "Активный",
    "Spectrum cycle": "Цикл спектра",
    "Static": "Статический",
    "Left-right wave": "Волна слева направо",
    "Breathing": "Дыхание",
    "Snake": "Змейка",
    "Magnetic radiation": "Магнитное излучение",
    "Rotation": "Вращение",
    "Center wave": "Волна из центра",
    "Colorful fountain": "Цветной фонтан",
    "Key laser": "Лазер клавиш",
    "Cross wave": "Перекрёстная волна",
    "Traffic": "Движение",
    "Ripple": "Рябь",
    "Dance": "Танец",
    "Random fountain": "Случайный фонтан",
    "Heart": "Сердце",
    "Performance + RGB": "Чувствительность + RGB",
    "Performance only": "Только чувствительность",
    "save": "сохранение",
    "load": "загрузку",
    "undo": "отмену",
    "remap": "переназначение",
    "Read the trigger table first. ": "Сначала считайте таблицу срабатывания. ",
    "Profile exported as JSON. Copy the text below.": "Профиль экспортирован в JSON. Скопируйте текст ниже.",
    "Profile imported locally. Nothing written to keyboard.": "Профиль импортирован локально. Записи на клавиатуру не было.",
    "Diagnostic snapshot complete. No settings written.": "Диагностический снимок готов. Настройки не записывались.",
    "Partial diagnostic snapshot. Review errors in the report.": "Частичный снимок. Проверьте ошибки в отчёте.",
    "Local profiles refreshed.": "Локальные профили обновлены.",
    "Profile already matches keyboard.": "Профиль уже соответствует клавиатуре.",
    "Firmware read successfully.": "Версия прошивки успешно считана.",
    "81 key assignments read. No writes performed.": "Считано 81 назначение. Записи не было.",
    "Original keymap restored and verified.": "Исходные назначения восстановлены и проверены.",
    "No changes needed.": "Изменений не требуется.",
    "RGB settings read successfully.": "Настройки RGB успешно считаны.",
    "RGB already matches keyboard.": "RGB уже соответствует настройкам клавиатуры.",
    "Disconnected.": "Отключено.",
    "Read complete · 81 keys.": "Чтение завершено · 81 клавиша.",
    "Verified all 81 keys. Backup: ": "Проверена 81 клавиша. Копия: ",
    "RGB verified. Backup: ": "RGB проверен. Копия: ",
    "Keymap verified. Backup: ": "Назначения проверены. Копия: ",
    "Profile verified. ": "Профиль проверен. ",
    "Native bridge is not ready. Use START-BOOG75.bat.": "Нет связи с Aether. Перезапустите программу.",
    "Unknown device error": "Неизвестная ошибка устройства",
    "Restore the most recent backup whose changed map exactly matches the current keyboard?": "Восстановить последнюю резервную копию, изменённая карта которой точно совпадает с текущей?",
    "Language": "Язык",
    "Interface scale": "Масштаб интерфейса",
    "Appearance": "Внешний вид",
    "About": "О программе",
    "Open theme editor": "Открыть настройки темы",
    "English": "English",
    "Russian": "Русский",
    "Interface preferences are local; changing them does not write to the keyboard.": "Настройки интерфейса локальные; их изменение не записывает данные на клавиатуру.",
    "Aether HE — BOOG75 edition": "Aether HE — версия для BOOG75",
    "Local profiles and backups are retained when uninstalling.": "Локальные профили и резервные копии сохраняются при удалении программы.",
    "Live key event test": "Тест событий клавиш",
    "Clear test": "Очистить тест",
    "Click the test area and press WASD or the arrow keys. Only these eight keys are observed, only while this area has focus. No USB writes, key injection, file logging or network transfer.": "Щёлкните по области теста и нажимайте WASD или стрелки. Отслеживаются только эти восемь клавиш и только при фокусе области. Без записи USB, генерации событий, журналирования в файлы или передачи по сети.",
    "Keyboard test area": "Область теста клавиатуры",
    "CLICK HERE TO FOCUS · release keys before leaving": "НАЖМИТЕ ДЛЯ ФОКУСА · отпустите клавиши перед выходом",
    "Down:": "Нажатия:",
    "· Up:": "· Отпускания:",
    "· Opposite-key overlap:": "· Перекрытие направлений:",
    "Key event history": "История событий клавиш",
    "No events yet.": "Событий пока нет.",
    "This shows delivered OS events, not switch depth, USB latency or hardware mode. Repeated partial strokes can help assess Rapid Trigger behavior; opposite-key overlap alone cannot prove SOCD is enabled or disabled.": "Это события ОС, а не глубина хода, задержка USB или аппаратный режим. Повторные неполные нажатия помогают оценить Rapid Trigger; перекрытие направлений само по себе не определяет состояние SOCD.",
    "0 mm": "0 мм",
    "2 mm": "2 мм",
    "4 mm": "4 мм",
    "Theme": "Тема",
    "Meletrix · 75% Hall effect": "Meletrix · 75% · эффект Холла",
    "Disconnect": "Отключить",
    "Gaming presets": "Игровые пресеты",
    "Select the physical keys below, then stage a preset. Presets change both fields locally; nothing is written until Review & Apply and Confirm write. They are starting points, not measured optimal settings.": "Выберите физические клавиши ниже и пресет. Он меняет оба поля локально; запись выполняется только после проверки и подтверждения. Это стартовые, а не измеренные оптимальные значения.",
    "mm": "мм",
    "The user's partial-release event test supports Rapid Trigger behavior in the existing mode 0x02. No independent initial actuation field or mode toggle has been verified. Lower values can cause unwanted inputs.": "Практический тест неполного отпускания подтверждает признаки Rapid Trigger в режиме 0x02. Отдельная начальная точка и переключатель режима не проверены. Малые значения могут вызвать случайные нажатия.",
    "selected ·": "выбрано ·",
    "read": "считано",
    "All editable": "Все доступные",
    "Arrows": "Стрелки",
    "Clear": "Снять выбор",
    "Read keyboard to load its 81 keys.": "Считайте клавиатуру для загрузки 81 клавиши.",
    "Key values: Press / Release (mm). Click to select multiple keys. Existing modes other than 0x02 are read-only.": "Значения: Press / Release (мм). Нажимайте для множественного выбора. Режимы, кроме 0x02, доступны только для чтения.",
    "Distance preview": "Шкала чувствительности",
    "Illustrative parameter scale, not live switch travel or an absolute actuation threshold.": "Условная шкала параметра, не измерение хода или абсолютного порога срабатывания.",
    "Selected:": "Выбрано:",
    "Selection includes a key outside mode 0x02 or unread data; writing is blocked.": "Выбор содержит клавишу не в режиме 0x02 или непрочитанные данные; запись заблокирована.",
    "Apply settings": "Применение настроек",
    "Native Press/Release tuning. Mode byte is preserved. No separate RT toggle or initial actuation field has been verified.": "Настройка Press/Release. Байт режима сохраняется. Отдельный переключатель RT и начальный порог не подтверждены.",
    "Review & Apply": "Проверить и применить",
    "Write": "Записать",
    "selected keys:": "выбранных клавиш:",
    ". All 81 records are backed up and verified. Close other configurators first.": ". Все 81 записи резервируются и проверяются. Закройте другие конфигураторы.",
    "Confirm write": "Подтвердить запись",
    "Cancel": "Отмена",
    "Native hardware effects · experimental on BOOG75 V11": "Аппаратные эффекты · BOOG75 V11",
    "Read RGB": "Считать RGB",
    "When linked, RGB is read automatically on entering Lighting. Read RGB refreshes from the keyboard; unconfirmed edits are discarded on re-entry. If reading fails, writing stays blocked.": "При подключении RGB считывается автоматически при входе во вкладку. Кнопка обновляет данные; неподтверждённые изменения сбрасываются при повторном входе. При ошибке чтения запись заблокирована.",
    "Lighting enabled": "Подсветка включена",
    "Effect": "Эффект",
    "Seven color slots": "Семь цветовых слотов",
    "Active slot:": "Активный слот:",
    ". Effect may override palette.": ". Эффект может переопределять палитру.",
    "Review RGB write": "Проверить запись RGB",
    "Confirm RGB write": "Подтвердить запись RGB",
    "Current hardware RGB settings will be backed up, written, and read back. Close other configurators first.": "Текущие аппаратные настройки RGB будут сохранены, записаны и считаны для проверки. Закройте другие конфигураторы.",
    "Local snapshots · Press / Release and optional RGB · no hardware slot switching": "Локальные профили · Press / Release и RGB по желанию · без смены аппаратных слотов",
    "Profile name": "Название профиля",
    "Refresh profiles": "Обновить профили",
    "Saved profiles": "Сохранённые профили",
    "No local profiles yet.": "Локальных профилей пока нет.",
    "Export": "Экспорт",
    "Load": "Загрузить",
    "Profile transfer": "Перенос профилей",
    "Export a saved profile, select and copy the JSON, or paste a BOOG75 profile here. Import saves locally under a new name; it never applies settings or replaces an existing profile. To import a copy, change its name field.": "Экспортируйте профиль и скопируйте JSON или вставьте профиль BOOG75 сюда. Импорт сохраняет новый локальный профиль без записи на клавиатуру и без замены существующего. Для копии измените поле name.",
    "Profile JSON": "JSON профиля",
    "Import locally": "Импортировать локально",
    "Clear JSON": "Очистить JSON",
    "New profile name": "Название нового профиля",
    "Confirm": "Подтвердить",
    "Diagnostics and experimental remapping · native BOOG75 protocol": "Диагностика и экспериментальное переназначение · протокол BOOG75",
    "Connection": "Подключение",
    "VID 36B5 · PID 2F8F · vendor interface FF01/0001": "VID 36B5 · PID 2F8F · интерфейс FF01/0001",
    "Auto-connect on next launch": "Автоподключение при следующем запуске",
    "Read firmware": "Считать прошивку",
    "Read keymap": "Считать назначения",
    "Experimental remapping": "Экспериментальное переназначение",
    "V30 / V11 / V18 only. Close other configurators. One ordinary key per write; the entire original map is backed up and verified. Fn and special assignments are protected.": "Только V30 / V11 / V18. Закройте другие конфигураторы. Одна обычная клавиша за запись; исходная карта резервируется и проверяется. Fn и специальные назначения защищены.",
    "Physical key": "Физическая клавиша",
    "Select key": "Выберите клавишу",
    "New assignment": "Новое назначение",
    "Select assignment": "Выберите назначение",
    "Review remap": "Проверить переназначение",
    "Undo last matching remap": "Отменить последнее совпадающее переназначение",
    "Key assignments": "Назначения клавиш",
    "Click an editable physical key to select it for remapping above. Dim keys are protected. Each tile shows the physical label, assigned key and raw bytes. Layout is the existing BOOG75 ANSI approximation; ISO physical geometry is not verified.": "Выберите доступную физическую клавишу для переназначения выше. Затемнённые клавиши защищены. Показаны физическая клавиша, назначение и байты. Геометрия ANSI приблизительная; ISO не проверена.",
    "Compatibility": "Совместимость",
    "SOCD, Rappy Snappy and DKS have user-tested cases. Mod Tap and Toggle Key are experimental. With firmware R127 and newer the keyboard calibrates itself. The program does not install firmware.": "SOCD, Rappy Snappy и DKS проверены в отдельных сценариях. Mod Tap и Toggle Key экспериментальны. С прошивкой R127 и новее клавиатура калибрует себя сама. Программа прошивку не ставит.",
    "Advanced diagnostics": "Расширенная диагностика",
    "Trigger modes on your keyboard": "Режимы срабатывания клавиатуры",
    "Read trigger modes": "Считать режимы",
    "keys": "клавиш",
    "The stock source defines 0x02 as NORMAL_3 and 0x05/0x06 as RAPID1/2, but its RT settings send Press/Release without switching modes. Separate activation is not verified.": "Родной код определяет 0x02 как NORMAL_3, а 0x05/0x06 как RAPID1/2, но настройки RT отправляют Press/Release без переключения режима. Отдельная активация не подтверждена.",
    "Diagnostic snapshot": "Диагностический снимок",
    "Reads firmware, trigger table, RGB and keymap using verified requests only. No experimental probes or writes. Not a complete backup: advanced slots and calibration are unavailable. Copy the report for troubleshooting; review it before sharing.": "Чтение прошивки, таблицы срабатывания, RGB и назначений только проверенными запросами. Без экспериментальных команд и записи. Это не полная копия: расширенные слоты и калибровка недоступны. Проверьте отчёт перед отправкой.",
    "Collect diagnostic snapshot": "Собрать диагностический снимок",
    "Diagnostic JSON": "JSON диагностики"
  };
  const Boog75Locale = React.createContext('en');
  const boog75Translate = (lang, s) => lang === 'ru' ? BOOG75_RU[s] ?? s : s;
  function boog75Status(lang, s) {
    if (lang !== 'ru') return s;
    if (Object.hasOwn(BOOG75_RU, s)) return BOOG75_RU[s];
    for (const prefix of ['Verified all 81 keys. Backup: ', 'RGB verified. Backup: ', 'Keymap verified. Backup: ', 'Profile verified. ']) if (s.startsWith(prefix)) return BOOG75_RU[prefix] + s.slice(prefix.length);
    const but = 'The profile is written, except: ',
      room = s.match(/^The profile has (\d+) macros that are not here, and there is room for (\d+)\./);
    if (s === 'The keyboard did not confirm a key of the Fn layer') return 'Клавиатура не подтвердила запись. Клавиша со знаком «?» могла остаться прежней: нажмите «Записать снова».';
    if (s === 'An operation of Advanced Keys was interrupted. Finish it on its screen first.') return 'Прервана запись расширенной клавиши. Сначала завершите её на экране «Расширенные клавиши».';
    if (s.startsWith(but)) return 'Профиль записан, кроме: ' + s.slice(but.length).replace('First press points and fine tuning', 'пороги первого нажатия и тонкая настройка').replace('this firmware has none', 'в этой прошивке их нет').replace('Advanced Keys that are off', 'выключенные расширенные клавиши').replace('Fn layers', 'слои Fn').replace(/(^|; )Light: /, '$1свет: ');
    if (room) return `В профиле макросов, которых здесь нет: ${room[1]}, а место есть для ${room[2]}. Сначала удалите лишний макрос.`;
    return s;
  }
  // Numbers in the text of the Russian window have a comma, as the number fields do. Keycaps keep the point.
  function boog75Num(lang, v) {
    return lang === 'ru' ? String(v).replace(/\./g, ',') : String(v);
  }
  // What may be written as the stock light of the keyboard; throws on anything else.
  function boog75HardwareRgb(raw) {
    const max = {
        on: 1,
        effect: 6,
        brightness: 9,
        speed: 3,
        index: 6
      },
      out = {};
    if (!raw || typeof raw !== 'object' || Array.isArray(raw) || Object.keys(raw).length !== 6) throw Error('Invalid hardware RGB settings');
    for (const k in max) {
      const v = raw[k];
      if (!Number.isInteger(v) || v < 0 || v > max[k]) throw Error('Invalid ' + k);
      out[k] = v;
    }
    if (!Array.isArray(raw.colors) || raw.colors.length !== 7 || raw.colors.some(c => typeof c !== 'string' || !/^#[0-9a-f]{6}$/i.test(c))) throw Error('Invalid RGB palette');
    return {
      ...out,
      colors: raw.colors.map(c => c.toLowerCase())
    };
  }
  function boog75Pref(key, allowed, fallback) {
    try {
      const v = localStorage.getItem(key);
      return allowed.includes(v) ? v : fallback;
    } catch {
      return fallback;
    }
  }
  // A second press sooner than this after the release is called suspicious, a press longer than this may be a stuck key (docs/DIAGNOSTICS.md).
  const BOOG75_FAST_MS = 30,
    BOOG75_LONG_MS = 5000;
  // Keys that pull the value of another one when they move: PULLS of firmware/R104/patch127.py, keys below the number and offsets. A test compares the two.
  const BOOG75_PULLS = [[45, [-1, 1, 14, 15]], [60, [-1, 1, 13, 14]], [81, [-1, 1, 8, 9, 10, 11, 12, 13]]];
  const boog75Pulls = (a, b) => a !== undefined && b !== undefined && BOOG75_PULLS.find(([below]) => a < below)[1].includes(b - a);
  const BOOG75_NEAR_MS = 200; // a repeat this soon after a press or a release of such a key may come from it
  const boog75Least = (a, b) => a === null ? b : b === null ? a : Math.min(a, b);
  // Caps Lock of Windows at the top of the window (owner, 26.12.2026). It asks the program, not the keyboard.
  function Boog75Caps({
    tx
  }) {
    const [on, setOn] = useState(null);
    useEffect(() => {
      let alive = true,
        timer = 0;
      const ask = async () => {
        if (!document.hidden && typeof window.pywebview?.api?.caps_lock === 'function') try {
          const r = await window.pywebview.api.caps_lock();
          if (alive && r?.ok) setOn(r.on);
        } catch (e) {}
        if (alive) timer = setTimeout(ask, 400);
      };
      ask();
      return () => {
        alive = false;
        clearTimeout(timer);
      };
    }, []);
    return on === null ? null : /*#__PURE__*/React.createElement("span", {
      "data-testid": "caps",
      "data-on": on ? '1' : '0',
      className: 'a2-caps' + (on ? ' on' : ''),
      title: on ? tx('Caps Lock is on', 'Caps Lock включён') : tx('Caps Lock is off', 'Caps Lock выключен')
    }, "Caps Lock");
  }
  // Shared focused OS-event tester. Counts transitions, not repeat events or synthetic releases.
  // early: a key that was already down before the test is shown as held, but never counted.
  function useBoog75Tester(allowed, {
    plain = false,
    cap = 10000,
    pair = false,
    early = false
  } = {}) {
    const [view, setView] = useState({
      keys: {},
      events: [],
      overlap: false,
      interrupted: false
    });
    const [duration, setDuration] = useState('500');
    const live = useRef({
      keys: {},
      events: [],
      overlap: false,
      interrupted: false
    });
    const start = useRef(performance.now()),
      seq = useRef(0),
      timer = useRef(null);
    const publish = next => {
      live.current = next;
      setView(next);
    };
    const schedule = () => {
      if (timer.current !== null) clearTimeout(timer.current);
      timer.current = null;
      const deadlines = Object.values(live.current.keys).filter(k => k.until > 0).map(k => k.until);
      if (!deadlines.length) return;
      timer.current = setTimeout(() => {
        const now = performance.now(),
          old = live.current;
        const keys = Object.fromEntries(Object.entries(old.keys).map(([code, k]) => [code, k.until && k.until <= now ? {
          ...k,
          until: 0
        } : k]));
        publish({
          ...old,
          keys
        });
        schedule();
      }, Math.max(1, Math.ceil(Math.min(...deadlines) - performance.now())));
    };
    const interrupt = () => {
      const old = live.current;
      if (!Object.values(old.keys).some(k => k.downAt !== null)) return;
      const keys = Object.fromEntries(Object.entries(old.keys).map(([code, k]) => [code, {
        ...k,
        downAt: null,
        upAt: null
      }]));
      publish({
        ...old,
        keys,
        interrupted: true
      });
    };
    const reset = () => {
      if (timer.current !== null) clearTimeout(timer.current);
      timer.current = null;
      start.current = performance.now();
      seq.current = 0;
      publish({
        keys: {},
        events: [],
        overlap: false,
        interrupted: false
      });
    };
    useEffect(() => {
      const hidden = () => {
        if (document.hidden) interrupt();
      };
      window.addEventListener('blur', interrupt);
      document.addEventListener('visibilitychange', hidden);
      return () => {
        window.removeEventListener('blur', interrupt);
        document.removeEventListener('visibilitychange', hidden);
        if (timer.current !== null) clearTimeout(timer.current);
      };
    }, []);
    // typing: the keys go into a text field too, so they keep their usual action. Tab leaves the field and is not counted.
    const record = (e, down, typing = false) => {
      if (!allowed.some(([code]) => code === e.code) || typing && e.code === 'Tab') return;
      if (plain && down && (e.ctrlKey || e.altKey || e.metaKey || e.shiftKey)) return;
      if (!typing) {
        e.preventDefault();
        e.stopPropagation();
      }
      const old = live.current,
        code = e.code,
        k = old.keys[code] || {
          hold: 0,
          release: 0,
          downAt: null,
          until: 0,
          upAt: null,
          early: false,
          unsure: false,
          last: null,
          min: null,
          max: null,
          gap: null,
          minGap: null,
          fast: 0,
          near: 0,
          nearGap: null
        };
      // The time of the event itself: a busy page does not stretch it.
      const at = e.nativeEvent?.timeStamp,
        now = at > 0 ? at : performance.now();
      const only = changes => publish({
        ...old,
        keys: {
          ...old.keys,
          [code]: {
            ...k,
            ...changes
          }
        }
      });
      if (e.repeat) {
        if (early && down && k.downAt === null) only({
          downAt: now,
          until: 0,
          early: true,
          unsure: false
        });
        return;
      }
      if (down && k.downAt !== null && !k.early) {
        only({
          downAt: now,
          unsure: false
        });
        return;
      } // its release was never delivered: do not measure across it
      if (!down && k.downAt === null) return;
      if (!down && k.early) {
        only({
          downAt: null,
          upAt: null,
          early: false
        });
        return;
      }
      const gap = down && k.upAt !== null ? Math.max(0, now - k.upAt) : null,
        length = down ? null : Math.max(0, now - k.downAt);
      const fast = gap !== null && gap < BOOG75_FAST_MS;
      const near = fast && Object.entries(old.keys).some(([c, o]) => {
        const last = o.downAt ?? o.upAt;
        return last != null && now - last >= 0 && now - last <= BOOG75_NEAR_MS && boog75Pulls(BOOG75_INDEX[c], BOOG75_INDEX[code]);
      });
      const next = down ? {
        ...k,
        hold: k.hold + 1,
        downAt: now,
        until: 0,
        early: false,
        unsure: false,
        gap,
        minGap: boog75Least(k.minGap, gap),
        fast: k.fast + (fast ? 1 : 0),
        near: k.near + (near ? 1 : 0),
        nearGap: near ? boog75Least(k.nearGap, gap) : k.nearGap
      } : {
        ...k,
        release: k.release + 1,
        downAt: null,
        upAt: now,
        until: now + Number(duration),
        unsure: false,
        last: length,
        min: boog75Least(k.min, length),
        max: Math.max(k.max ?? 0, length)
      };
      const keys = {
          ...old.keys,
          [code]: next
        },
        held = c => keys[c]?.downAt != null;
      // With both Shift keys down Windows may report only one release, so the other one is no proof of a stuck key.
      const other = {
        ShiftLeft: 'ShiftRight',
        ShiftRight: 'ShiftLeft'
      }[code];
      if (!down && other && held(other)) keys[other] = {
        ...keys[other],
        unsure: true
      };
      const overlap = old.overlap || pair && allowed.length === 2 && allowed.every(([c]) => held(c)) || [['KeyA', 'KeyD'], ['KeyW', 'KeyS'], ['ArrowLeft', 'ArrowRight'], ['ArrowUp', 'ArrowDown']].some(([a, b]) => held(a) && held(b));
      const item = {
        id: ++seq.current,
        code,
        kind: down ? 'DOWN' : 'UP',
        ms: Math.max(0, Math.round(now - start.current)),
        duration: down ? null : Math.round(length),
        gap: gap === null ? null : Math.floor(gap),
        near
      };
      publish({
        ...old,
        keys,
        overlap,
        events: [item, ...old.events].slice(0, cap)
      });
      schedule();
    };
    return {
      view,
      duration,
      setDuration,
      reset,
      interrupt,
      record
    };
  }
  function Boog75TesterTiles({
    allowed,
    view,
    tx
  }) {
    return /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-2"
    }, allowed.map(([c, label]) => {
      const k = view.keys[c],
        down = k?.downAt != null,
        recent = !down && !!k?.until;
      const state = down ? 'hold' : recent ? 'release' : 'idle';
      return /*#__PURE__*/React.createElement("div", {
        key: c,
        "data-testid": `event-key-${c}`,
        "data-state": state,
        className: "rounded-xl border border-[var(--line)] p-2",
        style: {
          minWidth: 92
        }
      }, /*#__PURE__*/React.createElement("div", {
        "aria-label": c + (down ? ' down' : ' up'),
        className: "rounded-lg border font-title text-xl grid place-items-center",
        style: {
          height: 48,
          background: down ? '#23734f' : recent ? '#245a91' : 'rgba(127,127,127,.08)',
          color: down || recent ? '#fff' : 'var(--text)'
        }
      }, label), /*#__PURE__*/React.createElement("div", {
        className: "font-mono text-xs mt-2 flex justify-between gap-2"
      }, /*#__PURE__*/React.createElement("span", null, tx('Hold', 'Нажатия')), /*#__PURE__*/React.createElement("b", {
        "data-testid": `hold-${c}`
      }, k?.hold || 0)), /*#__PURE__*/React.createElement("div", {
        className: "font-mono text-xs mt-1 flex justify-between gap-2"
      }, /*#__PURE__*/React.createElement("span", null, tx('Release', 'Отпускания')), /*#__PURE__*/React.createElement("b", {
        "data-testid": `release-${c}`
      }, k?.release || 0)));
    }));
  }
  function Boog75TesterOptions({
    tester,
    tx
  }) {
    return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3 mt-3 text-xs"
    }, /*#__PURE__*/React.createElement("label", null, tx('Release highlight duration', 'Подсветка отпускания'), " ", /*#__PURE__*/React.createElement("select", {
      "aria-label": "Release highlight duration",
      className: "bg-black/20 border rounded px-2 py-1",
      value: tester.duration,
      onChange: e => tester.setDuration(e.target.value)
    }, ['250', '500', '1000', '2000'].map(v => /*#__PURE__*/React.createElement("option", {
      key: v,
      value: v
    }, v, " ", tx('ms', 'мс'))))), /*#__PURE__*/React.createElement("span", {
      style: {
        color: '#51aa79'
      }
    }, "\u25CF ", tx('Hold', 'Нажатие')), /*#__PURE__*/React.createElement("span", {
      style: {
        color: '#6aa9ee'
      }
    }, "\u25CF ", tx('Release', 'Отпускание'))), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx('Hold counts new key downs; Release counts observed matching key ups. Auto-repeat ignored. Highlight only, no input delay.', '«Нажатия»: сколько раз клавиша нажата. «Отпускания»: сколько раз она после этого отпущена. Автоповтор не считается. Это только подсветка, ввод она не задерживает.')), tester.view.interrupted && /*#__PURE__*/React.createElement("p", {
      role: "status",
      className: "text-xs mt-2",
      style: {
        color: '#e9b353'
      }
    }, tx('Focus lost while a key was held. No release was invented; counts may be incomplete. Release keys and clear to restart.', 'Фокус потерян при удержании. Искусственное отпускание не добавлено; счётчики могут быть неполными. Отпустите клавиши и очистите тест.')));
  }
  function Boog75TesterHistory({
    view,
    label,
    tx,
    timed = false,
    context = null
  }) {
    const [notice, setNotice] = useState(''),
      [manual, setManual] = useState(null);
    const count = view.events[0]?.id || 0;
    const retained = view.events.length;
    const format = e => `${e.ms} ms · ${e.kind} · ${e.code}${e.duration !== null ? ` · ${e.duration} ms held` : ''}${e.gap !== null ? ` · ${e.gap} ms after its release` : ''}`;
    const whole = v => v === null ? null : Math.round(v);
    const snapshot = () => ({
      schema: 1,
      app: 'BOOG75 2.19.4',
      source: 'focused OS key events',
      test: label,
      context,
      interrupted: view.interrupted,
      overlap: view.overlap,
      observed_events: count,
      retained_events: retained,
      discarded_events: count - retained,
      keys: Object.fromEntries(Object.entries(view.keys).map(([code, k]) => [code, {
        hold: k.hold,
        release: k.release,
        held: k.downAt !== null,
        shortest_ms: whole(k.min),
        longest_ms: whole(k.max),
        shortest_gap_ms: k.minGap === null ? null : Math.floor(k.minGap),
        fast_repeats: k.fast,
        beside_a_moving_key: k.near
      }])),
      fast_repeat_limit_ms: BOOG75_FAST_MS,
      events: [...view.events].reverse()
    });
    const text = () => {
      const d = snapshot();
      return [`${d.app} · ${label}`, `Events: ${count}; retained: ${retained}; discarded: ${count - retained}`, `Focus interrupted: ${d.interrupted}`, `Configuration (local journal, not slot readback): ${JSON.stringify(context)}`, ...Object.entries(d.keys).map(([code, k]) => `${code}: Hold ${k.hold} / Release ${k.release} / held ${k.held}${k.longest_ms === null ? '' : ` / press ${k.shortest_ms}–${k.longest_ms} ms`}${k.shortest_gap_ms === null ? '' : ` / shortest gap ${k.shortest_gap_ms} ms`}${k.fast_repeats ? ` / repeats under ${d.fast_repeat_limit_ms} ms: ${k.fast_repeats}, beside a moving key: ${k.beside_a_moving_key}` : ''}`), '---', ...d.events.map(format)].join('\n');
    };
    const copy = async () => {
      const value = text();
      setNotice('');
      setManual(null);
      try {
        if (navigator.clipboard?.writeText) {
          await navigator.clipboard.writeText(value);
          setNotice(tx('Copied', 'Скопировано'));
          return;
        }
      } catch {}
      ;
      const field = document.createElement('textarea');
      field.value = value;
      field.style.cssText = 'position:fixed;left:-9999px;top:0';
      document.body.appendChild(field);
      field.select();
      let ok = false;
      try {
        ok = document.execCommand('copy');
      } catch {} finally {
        field.remove();
      }
      if (ok) setNotice(tx('Copied', 'Скопировано'));else {
        setManual(value);
        setNotice(tx('Clipboard unavailable. Select the text below and copy it.', 'Буфер недоступен. Выделите текст ниже и скопируйте.'));
      }
    };
    const save = kind => {
      const data = kind === 'json' ? JSON.stringify(snapshot(), null, 2) : text();
      const url = URL.createObjectURL(new Blob([data], {
        type: kind === 'json' ? 'application/json' : 'text/plain;charset=utf-8'
      }));
      const a = document.createElement('a');
      a.href = url;
      a.download = `boog75-event-log.${kind}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
      setNotice(tx('Export requested', 'Экспорт запрошен'));
    };
    useEffect(() => {
      if (!count) {
        setNotice('');
        setManual(null);
      }
    }, [count]);
    return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "mt-3 flex flex-wrap items-center gap-2 text-xs"
    }, /*#__PURE__*/React.createElement("b", null, tx('Event History', 'История событий')), /*#__PURE__*/React.createElement("span", {
      className: "opacity-70"
    }, tx('Latest', 'Последние'), " ", Math.min(retained, timed ? 60 : 40), " / ", retained, " ", tx('retained', 'сохранено'), count > retained ? ` · ${count - retained} ${tx('discarded', 'отброшено')}` : ''), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "border rounded px-2 py-1",
      disabled: !retained,
      onClick: copy
    }, tx('Copy log', 'Копировать журнал')), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "border rounded px-2 py-1",
      disabled: !retained,
      onClick: () => save('txt')
    }, tx('Export TXT', 'Экспорт TXT')), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "border rounded px-2 py-1",
      disabled: !retained,
      onClick: () => save('json')
    }, tx('Export JSON', 'Экспорт JSON'))), notice && /*#__PURE__*/React.createElement("p", {
      role: "status",
      className: "text-xs mt-1"
    }, notice), manual !== null && /*#__PURE__*/React.createElement("textarea", {
      readOnly: true,
      "aria-label": "Copy event log manually",
      rows: 6,
      className: "w-full mt-2 border rounded font-mono text-xs",
      style: {
        userSelect: 'text'
      },
      value: manual,
      onFocus: e => e.target.select()
    }), /*#__PURE__*/React.createElement("div", {
      className: "mt-3 max-h-48 overflow-auto font-mono text-xs",
      style: {
        userSelect: 'text',
        WebkitUserSelect: 'text'
      },
      "aria-label": label
    }, retained ? view.events.slice(0, timed ? 60 : 40).map(e => /*#__PURE__*/React.createElement("div", {
      key: e.id,
      className: "flex gap-3 items-baseline"
    }, /*#__PURE__*/React.createElement("span", null, timed ? `${e.ms} ms · ` : '', e.kind, " \xB7 ", e.code), /*#__PURE__*/React.createElement("span", {
      className: "opacity-70"
    }, timed ? '' : `${e.ms} ms`, e.duration !== null ? ` · ${tx(`${e.duration} ms held`, `нажатие ${e.duration} мс`)}` : ''), timed && e.gap !== null && /*#__PURE__*/React.createElement("span", {
      className: e.near ? 'text-amber-400' : 'opacity-70'
    }, tx(`${e.gap} ms after its release`, `пауза ${e.gap} мс`)))) : /*#__PURE__*/React.createElement("p", {
      className: "opacity-60"
    }, tx('No events yet.', 'Событий пока нет.'))));
  }
  function TravelCalibration({
    lang,
    buttonClass,
    cardClass,
    layout
  }) {
    const tx = (en, ru) => lang === 'ru' ? ru : en;
    const [s, set] = React.useState({
        stage: 'loading'
      }),
      [auto, setAuto] = React.useState(false);
    const lock = React.useRef(false),
      alive = React.useRef(true);
    const measuring = React.useRef(false),
      cancelPending = React.useRef(false);
    const active = ['rest', 'hold', 'release'].includes(s.stage);
    async function run(action, key = null) {
      if (action === 'cancel') {
        if (!measuring.current) return;
        if (lock.current) {
          cancelPending.current = true;
          return;
        }
        measuring.current = false;
      }
      if (action === 'sample' && !measuring.current) return;
      if (lock.current) return;
      if (action === 'start') measuring.current = true;
      lock.current = true;
      try {
        const r = await window.pywebview.api.calibration(action, key, auto);
        if (alive.current && !cancelPending.current) {
          measuring.current = ['rest', 'hold', 'release'].includes(r.stage);
          set(r);
          if (['open', 'save', 'reset'].includes(action)) setAuto(!!r.auto);
        }
      } catch {
        if (alive.current && !cancelPending.current) set({
          stage: 'error'
        });
      } finally {
        lock.current = false;
        if (cancelPending.current) {
          cancelPending.current = false;
          await run('cancel');
        }
      }
    }
    React.useEffect(() => {
      alive.current = true;
      run('open');
      const stop = () => run('cancel');
      window.addEventListener('blur', stop);
      return () => {
        alive.current = false;
        window.removeEventListener('blur', stop);
        stop();
      };
    }, []);
    React.useEffect(() => {
      if (!active) return;
      const timer = setTimeout(() => run(document.hidden ? 'cancel' : 'sample'), 110);
      const block = e => {
        e.preventDefault();
        e.stopImmediatePropagation();
      };
      window.addEventListener('keydown', block, true);
      return () => {
        clearTimeout(timer);
        window.removeEventListener('keydown', block, true);
      };
    }, [s]);
    const msg = {
      loading: tx('Checking…', 'Проверка…'),
      offline: tx('Connect the keyboard first.', 'Сначала подключите клавиатуру.'),
      unsupported: tx('Individual travel measurement requires R139 or R140.', 'Для замера хода отдельных клавиш нужна R139 или R140.'),
      ready: tx('Select a key with the mouse.', 'Выберите клавишу мышью.'),
      rest: tx('Release all keys.', 'Отпустите все клавиши.'),
      hold: tx('Press fully and hold', 'Нажмите до упора и удерживайте') + ' · ' + (1 + (s.count || 0)) + '/2',
      release: tx('Release the key.', 'Отпустите клавишу.'),
      retry: tx('Inconsistent or out of range. Select again.', 'Замеры расходятся или вне диапазона. Выберите клавишу снова.'),
      done: tx('Measured. Select another key or save.', 'Ход измерен. Выберите следующую клавишу или сохраните.'),
      applied: tx('Applied and verified.', 'Значения применены и проверены.'),
      timeout: tx('Time expired. Select again.', 'Время вышло. Выберите клавишу снова.'),
      error: tx('Check connection. Changes may be partial.', 'Проверьте подключение. Часть изменений могла примениться.')
    };
    const unavailable = ['loading', 'error', 'unsupported', 'offline'].includes(s.stage);
    return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(window.AetherBoog75Board, {
      layout: layout,
      label: tx('Keyboard', 'Клавиатура'),
      busy: active || unavailable,
      selected: new Set(s.key == null ? [] : [s.key]),
      onKey: i => {
        document.activeElement?.blur();
        run('start', i);
      },
      view: (i, k) => {
        const skipped = s.skip?.includes(i),
          pending = s.pending?.includes(i),
          saved = s.saved?.includes(i);
        const status = skipped ? tx('Skipped for safety', 'Пропущено для безопасности') : pending ? tx('Unsaved', 'Не сохранено') : saved ? tx('Saved', 'Сохранено') : '';
        const title = [s.names?.[i] || k.name, status].filter(Boolean).join(' · ');
        return {
          disabled: skipped,
          dim: skipped,
          badge: pending ? '●' : saved ? '✓' : null,
          off: pending,
          tone: pending ? .6 : saved ? .3 : undefined,
          label: title,
          title
        };
      }
    }), /*#__PURE__*/React.createElement("p", {
      className: 'a2-hint' + (active ? ' on' : ''),
      role: "status",
      "data-board-note": ""
    }, s.key != null ? s.names[s.key] + ' · ' : '', msg[s.stage]), /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-center text-[var(--text-dim)]",
      "data-board-note": ""
    }, !unavailable && /*#__PURE__*/React.createElement(React.Fragment, null, "\u2713 ", tx('Saved', 'Сохранено'), " ", s.saved.length, " \xB7 \u25CF ", tx('Unsaved', 'Не сохранено'), " ", s.pending.length, " \xB7 ", tx('Skipped for safety', 'Для безопасности пропущено'), " ", s.skip.length)), /*#__PURE__*/React.createElement("div", {
      className: "a2-head"
    }, /*#__PURE__*/React.createElement("h1", null, tx('Calibration', 'Калибровка'), " \xB7 R139 / R140")), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("p", null, tx('Press each key fully twice, without extra force. The shared sensor curve stays unchanged.', 'Дважды нажмите выбранную клавишу до упора без лишнего усилия. Общая кривая датчиков остаётся прежней.')), unavailable ? /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: s.stage === 'loading',
      onClick: () => run('open')
    }, tx('Check again', 'Проверить снова')) : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("p", null, tx('Keys still reach Windows. Disable macros, close other apps and skip shortcuts. Use the mouse.', 'Нажатия видит Windows. Отключите макросы, закройте другие приложения и пропустите опасные сочетания. Управляйте мышью.')), active ? /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: () => run('cancel')
    }, tx('Stop', 'Остановить')) : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("label", {
      className: "block my-3"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: auto,
      onChange: e => setAuto(e.target.checked)
    }), " ", tx('Apply on reconnect on this PC. Use with one board only.', 'Применять при подключении на этом ПК. Используйте только с одной платой.')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: !s.saved.length && !s.pending.length,
      onClick: () => run('save')
    }, tx('Save and apply', 'Сохранить и применить')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: () => {
        if (window.confirm(tx('Reset measured keys to original travel?', 'Вернуть исходный ход измеренных клавиш?'))) run('reset');
      }
    }, tx('Reset', 'Сбросить'))))));
  }
  function Boog75EventTester({
    buttonClass,
    cardClass,
    testKeys,
    prefix = "",
    context = null
  }) {
    const lang = React.useContext(Boog75Locale),
      t = s => boog75Translate(lang, s),
      tx = (en, ru) => lang === 'ru' ? ru : en;
    const allowed = testKeys || [['KeyW', 'W'], ['KeyA', 'A'], ['KeyS', 'S'], ['KeyD', 'D'], ['ArrowUp', '↑'], ['ArrowLeft', '←'], ['ArrowDown', '↓'], ['ArrowRight', '→']];
    const tester = useBoog75Tester(allowed, {
        plain: true,
        pair: !!testKeys
      }),
      {
        view
      } = tester;
    const downs = Object.values(view.keys).reduce((n, k) => n + k.hold, 0),
      ups = Object.values(view.keys).reduce((n, k) => n + k.release, 0);
    return /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex justify-between items-center gap-3"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-xl"
    }, t("Live key event test")), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: tester.reset
    }, prefix ? `Clear ${prefix} test` : t("Clear test"))), /*#__PURE__*/React.createElement("p", {
      className: "text-sm opacity-70 mt-2"
    }, t(testKeys ? "Click the test area and press the displayed keys. Only these keys are observed while focused. No logging or injection." : "Click the test area and press WASD or the arrow keys. Only these eight keys are observed, only while this area has focus. No USB writes, key injection, file logging or network transfer.")), /*#__PURE__*/React.createElement("div", {
      tabIndex: 0,
      role: "region",
      "aria-label": prefix ? `${prefix} test area` : t("Keyboard test area"),
      onKeyDown: e => tester.record(e, true),
      onKeyUp: e => tester.record(e, false),
      onBlur: tester.interrupt,
      className: "mt-4 rounded-xl border border-[var(--line)] p-4 outline-none focus:ring-2 focus:ring-[var(--accent)]",
      style: {
        cursor: 'text'
      }
    }, /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-xs mb-3"
    }, t("CLICK HERE TO FOCUS · release keys before leaving")), /*#__PURE__*/React.createElement(Boog75TesterTiles, {
      allowed: allowed,
      view: view,
      tx: tx
    }), /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-sm mt-4"
    }, t("Down:"), " ", downs, " ", t("· Up:"), " ", ups, " ", t(testKeys ? "Pair overlap:" : "· Opposite-key overlap:"), " ", t(view.overlap ? 'Observed' : 'Not observed'))), /*#__PURE__*/React.createElement(Boog75TesterOptions, {
      tester: tester,
      tx: tx
    }), /*#__PURE__*/React.createElement(Boog75TesterHistory, {
      view: view,
      label: prefix ? `${prefix} events` : t("Key event history"),
      tx: tx,
      context: context
    }), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-70 mt-3"
    }, t("This shows delivered OS events, not switch depth, USB latency or hardware mode. Repeated partial strokes can help assess Rapid Trigger behavior; opposite-key overlap alone cannot prove SOCD is enabled or disabled.")));
  }

  // Static reference layout, available even without a HID connection.
  const BOOG75_TEST_LAYOUT = [{
    "index": "0",
    "name": "Esc",
    "code": "Escape",
    "x": "10.0",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "1",
    "name": "F1",
    "code": "F1",
    "x": "57.5",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "2",
    "name": "F2",
    "code": "F2",
    "x": "95.5",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "3",
    "name": "F3",
    "code": "F3",
    "x": "133.5",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "4",
    "name": "F4",
    "code": "F4",
    "x": "171.5",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "5",
    "name": "F5",
    "code": "F5",
    "x": "219.0",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "6",
    "name": "F6",
    "code": "F6",
    "x": "257.0",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "7",
    "name": "F7",
    "code": "F7",
    "x": "295.0",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "8",
    "name": "F8",
    "code": "F8",
    "x": "333.0",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "9",
    "name": "F9",
    "code": "F9",
    "x": "380.5",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "10",
    "name": "F10",
    "code": "F10",
    "x": "418.5",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "11",
    "name": "F11",
    "code": "F11",
    "x": "456.5",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "12",
    "name": "F12",
    "code": "F12",
    "x": "494.5",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "13",
    "name": "F13",
    "code": "F13",
    "x": "542.0",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "14",
    "name": "Home",
    "code": "Home",
    "x": "580.0",
    "y": "15",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "15",
    "name": "` (Ё)",
    "code": "Backquote",
    "x": "10.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "16",
    "name": "1!",
    "code": "Digit1",
    "x": "48.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "17",
    "name": "2@",
    "code": "Digit2",
    "x": "86.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "18",
    "name": "3#",
    "code": "Digit3",
    "x": "124.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "19",
    "name": "4$",
    "code": "Digit4",
    "x": "162.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "20",
    "name": "5%",
    "code": "Digit5",
    "x": "200.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "21",
    "name": "6^",
    "code": "Digit6",
    "x": "238.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "22",
    "name": "7&",
    "code": "Digit7",
    "x": "276.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "23",
    "name": "8*",
    "code": "Digit8",
    "x": "314.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "24",
    "name": "9(",
    "code": "Digit9",
    "x": "352.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "25",
    "name": "0)",
    "code": "Digit0",
    "x": "390.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "26",
    "name": "-_",
    "code": "Minus",
    "x": "428.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "27",
    "name": "=+",
    "code": "Equal",
    "x": "466.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "28",
    "name": "Back",
    "code": "Backspace",
    "x": "504.0",
    "y": "57",
    "width": "73.0",
    "height": "39"
  }, {
    "index": "29",
    "name": "Del",
    "code": "Delete",
    "x": "580.0",
    "y": "57",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "30",
    "name": "Tab",
    "code": "Tab",
    "x": "10.0",
    "y": "99",
    "width": "54.0",
    "height": "39"
  }, {
    "index": "31",
    "name": "Q",
    "code": "KeyQ",
    "x": "67.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "32",
    "name": "W",
    "code": "KeyW",
    "x": "105.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "33",
    "name": "E",
    "code": "KeyE",
    "x": "143.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "34",
    "name": "R",
    "code": "KeyR",
    "x": "181.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "35",
    "name": "T",
    "code": "KeyT",
    "x": "219.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "36",
    "name": "Y",
    "code": "KeyY",
    "x": "257.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "37",
    "name": "U",
    "code": "KeyU",
    "x": "295.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "38",
    "name": "I",
    "code": "KeyI",
    "x": "333.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "39",
    "name": "O",
    "code": "KeyO",
    "x": "371.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "40",
    "name": "P",
    "code": "KeyP",
    "x": "409.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "41",
    "name": "[{",
    "code": "BracketLeft",
    "x": "447.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "42",
    "name": "]}",
    "code": "BracketRight",
    "x": "485.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "43",
    "name": "\\|",
    "code": "Backslash",
    "x": "523.0",
    "y": "99",
    "width": "54.0",
    "height": "39"
  }, {
    "index": "44",
    "name": "PgUp",
    "code": "PageUp",
    "x": "580.0",
    "y": "99",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "45",
    "name": "Caps",
    "code": "CapsLock",
    "x": "10.0",
    "y": "141",
    "width": "63.5",
    "height": "39"
  }, {
    "index": "46",
    "name": "A",
    "code": "KeyA",
    "x": "76.5",
    "y": "141",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "47",
    "name": "S",
    "code": "KeyS",
    "x": "114.5",
    "y": "141",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "48",
    "name": "D",
    "code": "KeyD",
    "x": "152.5",
    "y": "141",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "49",
    "name": "F",
    "code": "KeyF",
    "x": "190.5",
    "y": "141",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "50",
    "name": "G",
    "code": "KeyG",
    "x": "228.5",
    "y": "141",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "51",
    "name": "H",
    "code": "KeyH",
    "x": "266.5",
    "y": "141",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "52",
    "name": "J",
    "code": "KeyJ",
    "x": "304.5",
    "y": "141",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "53",
    "name": "K",
    "code": "KeyK",
    "x": "342.5",
    "y": "141",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "54",
    "name": "L",
    "code": "KeyL",
    "x": "380.5",
    "y": "141",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "55",
    "name": ";:",
    "code": "Semicolon",
    "x": "418.5",
    "y": "141",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "56",
    "name": "\" '",
    "code": "Quote",
    "x": "456.5",
    "y": "141",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "57",
    "name": "Enter",
    "code": "Enter",
    "x": "494.5",
    "y": "141",
    "width": "82.5",
    "height": "39"
  }, {
    "index": "58",
    "name": "PgDn",
    "code": "PageDown",
    "x": "580.0",
    "y": "141",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "59",
    "name": "L-Shift",
    "code": "ShiftLeft",
    "x": "10.0",
    "y": "183",
    "width": "82.5",
    "height": "39"
  }, {
    "index": "60",
    "name": "Z",
    "code": "KeyZ",
    "x": "95.5",
    "y": "183",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "61",
    "name": "X",
    "code": "KeyX",
    "x": "133.5",
    "y": "183",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "62",
    "name": "C",
    "code": "KeyC",
    "x": "171.5",
    "y": "183",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "63",
    "name": "V",
    "code": "KeyV",
    "x": "209.5",
    "y": "183",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "64",
    "name": "B",
    "code": "KeyB",
    "x": "247.5",
    "y": "183",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "65",
    "name": "N",
    "code": "KeyN",
    "x": "285.5",
    "y": "183",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "66",
    "name": "M",
    "code": "KeyM",
    "x": "323.5",
    "y": "183",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "67",
    "name": ",<",
    "code": "Comma",
    "x": "361.5",
    "y": "183",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "68",
    "name": ".>",
    "code": "Period",
    "x": "399.5",
    "y": "183",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "69",
    "name": "/?",
    "code": "Slash",
    "x": "437.5",
    "y": "183",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "70",
    "name": "R-Shift",
    "code": "ShiftRight",
    "x": "475.5",
    "y": "183",
    "width": "63.5",
    "height": "39"
  }, {
    "index": "71",
    "name": "Up",
    "code": "ArrowUp",
    "x": "542.0",
    "y": "183",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "72",
    "name": "L-Ctrl",
    "code": "ControlLeft",
    "x": "10.0",
    "y": "225",
    "width": "44.5",
    "height": "39"
  }, {
    "index": "73",
    "name": "L-Win",
    "code": "MetaLeft",
    "x": "57.5",
    "y": "225",
    "width": "44.5",
    "height": "39"
  }, {
    "index": "74",
    "name": "L-Alt",
    "code": "AltLeft",
    "x": "105.0",
    "y": "225",
    "width": "44.5",
    "height": "39"
  }, {
    "index": "75",
    "name": "Space",
    "code": "Space",
    "x": "152.5",
    "y": "225",
    "width": "234.5",
    "height": "39"
  }, {
    "index": "76",
    "name": "R-Alt",
    "code": "AltRight",
    "x": "390.0",
    "y": "225",
    "width": "44.5",
    "height": "39"
  }, {
    "index": "77",
    "name": "Fn",
    "code": "KeyFn",
    "x": "437.5",
    "y": "225",
    "width": "44.5",
    "height": "39"
  }, {
    "index": "78",
    "name": "Lt",
    "code": "ArrowLeft",
    "x": "504.0",
    "y": "225",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "79",
    "name": "Dn",
    "code": "ArrowDown",
    "x": "542.0",
    "y": "225",
    "width": "35.0",
    "height": "39"
  }, {
    "index": "80",
    "name": "Rt",
    "code": "ArrowRight",
    "x": "580.0",
    "y": "225",
    "width": "35.0",
    "height": "39"
  }];
  const BOOG75_INDEX = Object.fromEntries(BOOG75_TEST_LAYOUT.map(k => [k.code, Number(k.index)]));
  // Which key types a character, on the English layout: a name like "1!" has both characters of the key.
  const BOOG75_KEY_OF = {
    ' ': 75,
    ...Object.fromEntries(BOOG75_TEST_LAYOUT.flatMap(k => {
      const n = k.name.replace(/ /g, '');
      return n.length === 1 ? [[n, Number(k.index)], [n.toLowerCase(), Number(k.index)]] : n.length === 2 && !/^F\d|[A-Za-z]/.test(n) ? [...n].map(c => [c, Number(k.index)]) : [];
    }))
  };
  // What the test noticed, in words. Time only: a bounce and a quick real repeat look the same, so nothing here is a verdict.
  function Boog75Findings({
    keys,
    now,
    name,
    tx,
    seconds
  }) {
    const found = [];
    for (const {
      code
    } of BOOG75_TEST_LAYOUT) {
      const k = keys[code];
      if (!k) continue;
      if (boog75Stuck(k, now)) found.push([code, 'stuck', tx(`held for ${Math.floor((now - k.downAt) / 1000)} s. If you are not holding it, it is stuck: look at its depth on “Key depth”.`, `нажата уже ${Math.floor((now - k.downAt) / 1000)} с. Если вы её не держите, она залипла: посмотрите её глубину на экране «Глубина».`)]);
      if (k.max !== null && k.max >= BOOG75_LONG_MS) found.push([code, 'long', tx(`was held for ${seconds(k.max)} s and then released. If you did not hold it, it stuck for that time.`, `была нажата ${seconds(k.max)} с и отпустилась. Если вы её не держали, она на это время залипала.`)]);
      if (k.near) found.push([code, 'double', tx(`pressed again sooner than ${BOOG75_FAST_MS} ms after the release while a key beside it was moving, times: ${k.near}. The shortest gap is ${Math.floor(k.nearGap)} ms.`, `снова нажалась раньше чем через ${BOOG75_FAST_MS} мс после отпускания, а рядом в это время двигалась другая клавиша, раз: ${k.near}. Самая короткая пауза ${Math.floor(k.nearGap)} мс.`)]);
    }
    const alone = BOOG75_TEST_LAYOUT.map(({
      code
    }) => [code, (keys[code]?.fast || 0) - (keys[code]?.near || 0)]).filter(([, n]) => n > 0);
    return /*#__PURE__*/React.createElement("div", {
      role: "status",
      "data-testid": "full-findings",
      className: "text-sm mt-3"
    }, found.length ? /*#__PURE__*/React.createElement("ul", {
      className: "space-y-1"
    }, found.map(([code, kind, text]) => /*#__PURE__*/React.createElement("li", {
      key: code + kind,
      "data-testid": `found-${kind}-${code}`,
      className: "text-amber-400"
    }, /*#__PURE__*/React.createElement("b", null, name(code)), ": ", text))) : /*#__PURE__*/React.createElement("p", {
      className: "opacity-75"
    }, tx('No suspicious repeats and no stuck keys so far.', 'Подозрительных повторов и залипших клавиш пока нет.')), alone.length > 0 && /*#__PURE__*/React.createElement("p", {
      className: "opacity-75 mt-1",
      "data-testid": "full-fast"
    }, tx('Other fast repeats: ', 'Других быстрых повторов: '), alone.reduce((n, [, x]) => n + x, 0), " (", alone.map(([code, n]) => `${name(code)} ${n}`).join(', '), "). ", tx('No key beside was moving, so this is most likely the finger itself.', 'Рядом ничего не двигалось, поэтому скорее всего это сам палец.')));
  }
  // Messages to type. Each has all 26 letters, `ui-functions` checks it.
  const BOOG75_TYPING = ['Hey Max! Quick question: did you fix the jazz vibes for Kate? We play a big game tonight, so bring cold water.', 'The quick brown fox jumps over the lazy dog. Pack my box with five dozen liquor jugs.', 'How vexingly quick daft zebras jump! Sphinx of black quartz, judge my vow.', 'The five boxing wizards jump quickly. Jackdaws love my big sphinx of quartz.'];
  // The typed text against the beginning of the message with the fewest differences, so one double letter does not spoil all that follows.
  function boog75Compare(sample, typed) {
    const n = sample.length,
      m = typed.length,
      cost = [Array.from({
        length: n + 1
      }, (_, j) => j)];
    for (let i = 1; i <= m; i++) {
      const up = cost[i - 1],
        row = [i];
      for (let j = 1; j <= n; j++) row.push(Math.min(up[j - 1] + (typed[i - 1] === sample[j - 1] ? 0 : 1), up[j] + 1, row[j - 1] + 1));
      cost.push(row);
    }
    let place = 0;
    for (let j = 1; j <= n; j++) {
      const a = cost[m][j],
        b = cost[m][place];
      if (a < b || a === b && Math.abs(j - m) < Math.abs(place - m)) place = j;
    }
    // The last letter may be a wrong one or one too many. If the key right before it pulls its key, it is taken for one too many.
    if (m > 1 && place && typed[m - 1] !== sample[place - 1] && cost[m][place - 1] === cost[m][place] && boog75Pulls(BOOG75_KEY_OF[typed[m - 2]], BOOG75_KEY_OF[typed[m - 1]])) place--;
    const marks = Array(n).fill(''),
      twice = [],
      extra = [],
      missed = [],
      wrong = [];
    let after = 0; // extra letters whose key is pulled by the key typed right before
    for (let i = m, j = place; i || j;) {
      const c = cost[i][j];
      if (i && j && c === cost[i - 1][j - 1] + (typed[i - 1] === sample[j - 1] ? 0 : 1)) {
        i--;
        j--;
        marks[j] = typed[i] === sample[j] ? 'ok' : 'wrong';
        if (marks[j] === 'wrong') wrong.unshift([typed[i], sample[j]]);
      } else if (i && c === cost[i - 1][j] + 1) {
        i--;
        (typed[i] === typed[i - 1] || typed[i] === typed[i + 1] ? twice : extra).unshift(typed[i]);
        if (i && boog75Pulls(BOOG75_KEY_OF[typed[i - 1]], BOOG75_KEY_OF[typed[i]])) after++;
      } else {
        j--;
        marks[j] = 'missed';
        missed.unshift(sample[j]);
      }
    }
    return {
      marks,
      place,
      twice,
      extra,
      missed,
      wrong,
      after,
      errors: cost[m][place]
    };
  }
  // Numbers of one text for the count by firmware (boog75_typing.py). A mistake that was corrected counts too.
  const BOOG75_KINDS = ['extra', 'missed', 'wrong', 'twice'],
    BOOG75_NONE = {
      extra: 0,
      missed: 0,
      wrong: 0,
      twice: 0,
      after: 0
    };
  const boog75Kinds = f => ({
    extra: f.extra.length,
    missed: f.missed.length,
    wrong: f.wrong.length,
    twice: f.twice.length,
    after: f.after
  });
  const boog75Sum = (a, b) => Object.fromEntries(Object.keys(BOOG75_NONE).map(k => [k, a[k] + b[k]]));
  // The mistakes of `a` that `b` does not have. One more letter can turn a wrong one into a missing one, that is no new mistake.
  function boog75Less(a, b) {
    const out = {};
    let left = BOOG75_KINDS.reduce((n, k) => n + a[k] - b[k], 0);
    for (const k of BOOG75_KINDS) {
      out[k] = Math.max(0, Math.min(left, a[k] - b[k]));
      left -= out[k];
    }
    return {
      ...out,
      after: Math.max(0, Math.min(a.after - b.after, out.extra + out.twice))
    };
  }
  class Boog75Count {
    constructor(sample) {
      this.sample = sample;
      this.fresh();
    }
    fresh() {
      this.chars = 0;
      this.sent = {
        ...BOOG75_NONE,
        chars: 0
      };
      this.gone = BOOG75_NONE;
      this.now = BOOG75_NONE;
      this.peak = null;
      this.skip = false;
      this.over = false;
    }
    // One change of the field. Returns the numbers to store, or null.
    step(before, after) {
      if (!after) {
        const last = this.take();
        this.fresh();
        return last;
      }
      if (this.over) return null;
      if (after.length > before.length) {
        if (this.peak) {
          this.gone = boog75Sum(this.gone, boog75Less(this.peak, this.now));
          this.peak = null;
        }
      } else this.peak ??= this.now;
      if (after.length > before.length + 1 || /[а-яё]/i.test(after)) this.skip = true; // pasted, or the other layout
      if (after.length >= before.length) this.chars++;
      const found = boog75Compare(this.sample, after);
      this.now = boog75Kinds(found);
      if (found.place < this.sample.length || after.length <= before.length) return null;
      const last = this.take();
      this.over = true;
      return last;
    }
    // What is new since the last time. Text of one's own, with every third letter wrong, says nothing about the keyboard.
    take() {
      const all = boog75Sum(boog75Sum(this.gone, this.now), this.peak ? boog75Less(this.peak, this.now) : BOOG75_NONE),
        errors = BOOG75_KINDS.reduce((n, k) => n + all[k], 0);
      if (this.over || this.skip || !this.chars || errors * 3 > this.chars) return null;
      const news = {
        chars: this.chars - this.sent.chars,
        ...boog75Less(all, this.sent)
      };
      this.sent = {
        ...all,
        chars: this.chars
      };
      return Object.values(news).some(Boolean) ? news : null;
    }
  }
  window.AetherBoog75Counting = {
    pulls: BOOG75_PULLS,
    Count: Boog75Count,
    compare: boog75Compare,
    keyOf: BOOG75_KEY_OF
  };
  function Boog75TypingNumbers({
    stats,
    clear,
    buttonClass,
    lang,
    tx
  }) {
    const [sure, setSure] = useState(null),
      name = n => n === 'unknown' ? tx('Unknown', 'Не определена') : n === 'other' ? tx('another', 'другая') : n;
    const heads = [tx('Firmware', 'Прошивка'), tx('Characters', 'Знаков'), tx('Extra', 'Лишние'), tx('Missing', 'Пропавшие'), tx('Wrong', 'Не те'), tx('Twice', 'Двойные'), tx('Extra right after a key beside it', 'Лишняя сразу после соседней'), tx('All for 1000 characters', 'Всего на 1000 знаков'), ''];
    return /*#__PURE__*/React.createElement("div", {
      className: "mt-3 border-t border-[var(--line)] pt-3",
      "data-testid": "typing-numbers"
    }, /*#__PURE__*/React.createElement("h4", {
      className: "font-semibold text-sm"
    }, tx('Mistakes by firmware', 'Счёт ошибок по прошивкам')), stats.rows.length ? /*#__PURE__*/React.createElement("div", {
      className: "overflow-x-auto"
    }, /*#__PURE__*/React.createElement("table", {
      className: "w-full text-xs text-left mt-1",
      style: {
        fontVariantNumeric: 'tabular-nums'
      }
    }, /*#__PURE__*/React.createElement("thead", null, /*#__PURE__*/React.createElement("tr", {
      className: "opacity-75"
    }, heads.map(h => /*#__PURE__*/React.createElement("th", {
      key: h,
      className: "font-normal pr-3 py-1 align-bottom"
    }, h)))), /*#__PURE__*/React.createElement("tbody", null, stats.rows.map(r => {
      const all = r.extra + r.missed + r.wrong + r.twice;
      return /*#__PURE__*/React.createElement("tr", {
        key: r.name,
        "data-testid": 'typing-row-' + r.name
      }, [/*#__PURE__*/React.createElement("b", null, name(r.name), r.name === stats.name ? tx(' (now)', ' (сейчас)') : ''), r.chars, r.extra, r.missed, r.wrong, r.twice, r.after, r.chars ? boog75Num(lang, (all * 1000 / r.chars).toFixed(1)) : '—'].map((v, i) => /*#__PURE__*/React.createElement("td", {
        key: i,
        className: "pr-3 py-1"
      }, v)), /*#__PURE__*/React.createElement("td", {
        className: "py-1 text-right"
      }, sure === r.name ? /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("button", {
        type: "button",
        className: buttonClass,
        onClick: () => {
          setSure(null);
          clear(r.name);
        }
      }, tx('Yes, reset', 'Да, сбросить')), " ", /*#__PURE__*/React.createElement("button", {
        type: "button",
        className: buttonClass,
        onClick: () => setSure(null)
      }, tx('No', 'Нет'))) : /*#__PURE__*/React.createElement("button", {
        type: "button",
        className: buttonClass,
        onClick: () => setSure(r.name)
      }, tx('Reset', 'Сбросить'))));
    })))) : /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1",
      "data-testid": "typing-empty"
    }, tx('Nothing counted yet. Type one of the texts.', 'Пока ничего не посчитано. Наберите один из текстов.')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx('Only numbers are kept, never the text. Mistakes that you corrected count too, and so do slips of the finger. To compare two firmwares you need thousands of characters with each: over one or two texts the difference is chance.', 'Сохраняются только числа, сам текст нет. Исправленные ошибки тоже считаются, и промахи пальцев тоже. Чтобы сравнить две прошивки, нужны тысячи знаков на каждой: на одном-двух текстах разница случайна.')));
  }
  const BOOG75_TYPING_MARK = {
    ok: {
      color: '#51aa79'
    },
    wrong: {
      color: '#ff8d84',
      background: 'rgba(224,82,82,.28)',
      borderRadius: 3
    },
    missed: {
      color: '#e9b353',
      background: 'rgba(233,179,83,.2)',
      borderRadius: 3
    }
  };
  function Boog75Typing({
    tester,
    buttonClass,
    lang,
    tx
  }) {
    const [number, setNumber] = useState(0),
      [value, setValue] = useState(''),
      [time, setTime] = useState([0, 0]);
    const field = useRef(null),
      sample = BOOG75_TYPING[number],
      typed = value.replace(/\s/g, ' ');
    const found = useMemo(() => boog75Compare(sample, typed), [sample, typed]);
    // Kept between key presses: the tester draws the whole screen again at every one of them.
    const text = useMemo(() => [...sample].map((c, i) => /*#__PURE__*/React.createElement("span", {
      key: i,
      "data-mark": found.marks[i],
      style: {
        ...BOOG75_TYPING_MARK[found.marks[i]],
        ...(typed && i === found.place ? {
          boxShadow: 'inset 0 -2px 0 var(--accent)'
        } : {})
      }
    }, c)), [sample, typed, found]);
    const [stats, setStats] = useState(null),
      count = useRef(null),
      able = typeof window.pywebview?.api?.typing_add === 'function';
    count.current ??= new Boog75Count(sample);
    const native = (name, ...args) => window.pywebview.api[name](...args).then(r => {
      if (r?.ok) setStats(r.typing);
    }).catch(() => {});
    const keep = news => {
      if (news && able) native('typing_add', news);
    };
    useEffect(() => {
      if (able) native('typing_stats');
      return () => keep(count.current.take());
    }, []);
    const restart = next => {
      keep(count.current.take());
      count.current = new Boog75Count(BOOG75_TYPING[next]);
      setNumber(next);
      setValue('');
      field.current?.focus();
    };
    const type = e => {
      const now = performance.now(),
        next = e.target.value;
      setTime(old => value ? [old[0], now] : [now, now]);
      keep(count.current.step(typed, next.replace(/\s/g, ' ')));
      setValue(next);
    };
    const whole = found.place === sample.length,
      minutes = (time[1] - time[0]) / 60000;
    const show = c => c === ' ' ? tx('space', 'пробел') : c,
      list = a => a.slice(0, 12).map(show).join(', ') + (a.length > 12 ? '…' : '');
    const russian = /[а-яё]/i.test(typed);
    const kinds = [[tx('Came twice', 'Напечатались дважды'), list(found.twice)], [tx('Not needed', 'Лишние'), list(found.extra)], [tx('Missing', 'Не напечатались'), list(found.missed)], [tx('Other than asked', 'Не те'), found.wrong.slice(0, 12).map(([a, b]) => tx(`${show(a)} for ${show(b)}`, `${show(a)} вместо ${show(b)}`)).join(', ') + (found.wrong.length > 12 ? '…' : '')]].filter(([, text]) => text);
    return /*#__PURE__*/React.createElement("div", {
      className: "mt-4 rounded-xl border border-[var(--line)] p-3"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap justify-between items-center gap-2"
    }, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg"
    }, tx('Try typing', 'Попробуйте напечатать')), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2"
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      disabled: !value,
      onClick: () => restart(number)
    }, tx('Start over', 'Начать заново')), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: buttonClass,
      onClick: () => restart((number + 1) % BOOG75_TYPING.length)
    }, tx('Another text', 'Другой текст')))), /*#__PURE__*/React.createElement("p", {
      "data-testid": "typing-sample",
      lang: "en",
      className: "font-mono text-base mt-2",
      style: {
        lineHeight: 1.7
      }
    }, text), /*#__PURE__*/React.createElement("textarea", {
      ref: field,
      "data-testid": "typing-field",
      "aria-label": tx('Typing field', 'Поле для набора'),
      lang: "en",
      rows: 2,
      maxLength: 400,
      spellCheck: false,
      autoComplete: "off",
      autoCorrect: "off",
      autoCapitalize: "off",
      className: "w-full mt-2 border border-[var(--line)] rounded-lg p-2 font-mono text-base bg-black/20 outline-none focus:ring-2 focus:ring-[var(--accent)]",
      style: {
        lineHeight: 1.7,
        resize: 'none',
        userSelect: 'text',
        WebkitUserSelect: 'text'
      },
      placeholder: tx('Click here and type the text above', 'Кликните сюда и печатайте текст, который выше'),
      value: value,
      onChange: type,
      onKeyDown: e => tester.record(e, true, true),
      onKeyUp: e => tester.record(e, false, true),
      onBlur: () => {
        tester.interrupt();
        keep(count.current.take());
      }
    }), /*#__PURE__*/React.createElement("div", {
      className: "text-sm mt-1",
      "data-testid": "typing-result",
      style: {
        minHeight: 42
      }
    }, !value ? /*#__PURE__*/React.createElement("p", {
      className: "opacity-75"
    }, tx('The keyboard below counts these presses as well. The text is not saved anywhere.', 'Клавиатура ниже считает и эти нажатия. Текст никуда не сохраняется.')) : russian ? /*#__PURE__*/React.createElement("p", {
      className: "text-amber-400"
    }, tx('The Russian layout is on. Switch to English.', 'Включена русская раскладка. Переключитесь на английскую.')) : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("p", null, tx('Typed', 'Набрано'), " ", found.place, " ", tx('of', 'из'), " ", sample.length, " \xB7 ", tx('Mistakes', 'Ошибок'), ": ", /*#__PURE__*/React.createElement("b", null, found.errors), typed.length >= 10 && minutes > 0 && /*#__PURE__*/React.createElement(React.Fragment, null, " \xB7 ", Math.round((typed.length - 1) / minutes), " ", tx('characters a minute', 'знаков в минуту')), whole && /*#__PURE__*/React.createElement("b", null, found.errors ? tx(' · Done', ' · Готово') : tx(' · Done, no mistakes', ' · Готово, без ошибок'))), kinds.length > 0 && /*#__PURE__*/React.createElement("p", {
      className: "text-amber-400"
    }, kinds.map(([name, text], i) => /*#__PURE__*/React.createElement(React.Fragment, {
      key: name
    }, i ? ' · ' : '', name, ": ", /*#__PURE__*/React.createElement("b", {
      className: "font-mono"
    }, text)))))), stats && /*#__PURE__*/React.createElement(Boog75TypingNumbers, {
      stats,
      buttonClass,
      lang,
      tx,
      clear: n => native('typing_clear', n)
    }));
  }
  const boog75Stuck = (k, now) => k.downAt !== null && !k.unsure && now - k.downAt >= BOOG75_LONG_MS;
  function Boog75FullTester({
    buttonClass,
    cardClass
  }) {
    const lang = React.useContext(Boog75Locale),
      tx = (en, ru) => lang === 'ru' ? ru : en;
    const allowed = BOOG75_TEST_LAYOUT.filter(k => k.code !== 'KeyFn').map(k => [k.code, k.name]);
    const tester = useBoog75Tester(allowed, {
        early: true
      }),
      {
        view
      } = tester;
    const [now, setNow] = useState(0),
      holding = Object.values(view.keys).some(k => k.downAt !== null);
    useEffect(() => {
      if (!holding) return;
      const tick = () => setNow(performance.now());
      tick();
      const id = setInterval(tick, 250);
      return () => clearInterval(id);
    }, [holding]);
    const name = code => window.AetherBoog75Key.name(BOOG75_TEST_LAYOUT.find(k => k.code === code));
    const seconds = ms => (ms / 1000).toFixed(1).replace('.', lang === 'ru' ? ',' : '.'),
      ms = v => v === null ? '—' : Math.round(v);
    const missing = allowed.filter(([c]) => !view.keys[c]?.hold),
      pressed = allowed.filter(([c]) => view.keys[c]?.hold);
    const last = view.events[0],
      lastKey = last && view.keys[last.code];
    const totals = Object.values(view.keys).reduce((a, k) => [a[0] + k.hold, a[1] + k.release], [0, 0]);
    const tested = Object.values(view.keys).filter(k => k.release > 0).length;
    return /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap justify-between items-center gap-3"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-xl"
    }, tx('Whole keyboard', 'Вся клавиатура')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: tester.reset
    }, tx('Clear test', 'Очистить тест'))), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2"
    }, tx('Click the keyboard area to focus. Tests delivered OS key events, not physical travel or USB latency. Remapped keys appear as their output; other keyboards can also produce events. Fn is not normally delivered to the OS. System shortcuts may be intercepted.', 'Кликните по клавиатуре. Тестирует события ОС, не ход свитча и не USB-задержку. Переназначенные клавиши отображаются по их выходному коду; события других клавиатур также учитываются. Fn обычно не передаётся в ОС. Системные сочетания могут перехватываться.')), /*#__PURE__*/React.createElement(Boog75Typing, {
      tester: tester,
      buttonClass: buttonClass,
      lang: lang,
      tx: tx
    }), /*#__PURE__*/React.createElement("div", {
      tabIndex: 0,
      role: "region",
      "aria-label": "Full keyboard test area",
      onKeyDown: e => tester.record(e, true),
      onKeyUp: e => tester.record(e, false),
      onBlur: tester.interrupt,
      className: "mt-4 rounded-xl border border-[var(--line)] p-3 outline-none focus:ring-2 focus:ring-[var(--accent)]"
    }, /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-xs mb-2"
    }, tx('CLICK HERE TO FOCUS · release keys before leaving', 'КЛИКНИТЕ ДЛЯ ФОКУСА · отпустите клавиши перед выходом')), /*#__PURE__*/React.createElement(window.AetherBoog75Case, null, BOOG75_TEST_LAYOUT.map(k => {
      const c = k.code,
        v = view.keys[c],
        down = v?.downAt != null,
        recent = !down && !!v?.until,
        fn = c === 'KeyFn',
        stuck = !!v && boog75Stuck(v, now),
        fast = !!v?.near;
      return /*#__PURE__*/React.createElement("div", {
        key: c,
        "data-testid": `full-key-${c}`,
        "data-found": stuck ? 'stuck' : fast ? 'double' : '',
        "data-state": fn ? 'unobservable' : down ? 'hold' : recent ? 'release' : 'idle',
        title: fn ? 'Fn: no standard OS event' : `${k.name} · ${tx('Press', 'Нажатия')} ${v?.hold || 0} / ${tx('Release', 'Отпускания')} ${v?.release || 0}`,
        style: {
          ...window.AetherBoog75Key.pos(k),
          ...(down || recent ? {
            background: stuck ? '#9a4a1c' : down ? '#23734f' : '#245a91',
            color: '#fff'
          } : v?.hold ? {
            background: 'color-mix(in srgb, var(--accent) 20%, var(--a2-key))'
          } : {}),
          ...(fast || stuck ? {
            borderColor: '#f0b45a'
          } : {})
        },
        className: 'a2-key' + (fn ? ' dim' : '')
      }, (fast || stuck) && /*#__PURE__*/React.createElement("span", {
        "aria-hidden": "true",
        className: "a2-key-badge off",
        style: {
          fontSize: 'clamp(11px,1.9cqw,19px)',
          fontWeight: 700,
          top: 0,
          lineHeight: 1.1
        }
      }, "!"), /*#__PURE__*/React.createElement("span", {
        className: "a2-key-name"
      }, window.AetherBoog75Key.name(k)), /*#__PURE__*/React.createElement("span", {
        className: "a2-key-main"
      }, fn ? '—' : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("b", {
        "data-testid": `full-press-${c}`
      }, v?.hold || 0), "/", /*#__PURE__*/React.createElement("b", {
        "data-testid": `full-release-${c}`
      }, v?.release || 0))));
    })), /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-sm mt-3",
      "data-testid": "full-totals"
    }, tx('Press', 'Нажатия'), ": ", totals[0], " \xB7 ", tx('Release', 'Отпускания'), ": ", totals[1], " \xB7 ", tx('Tested output codes', 'Проверенные коды'), ": ", tested, "/80"), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2",
      "data-testid": "full-last"
    }, !last ? tx('Press each key once. A key that has come gets a tint.', 'Нажмите каждую клавишу по разу. Клавиша, от которой пришло нажатие, получает оттенок.') : /*#__PURE__*/React.createElement(React.Fragment, null, tx('Last key: ', 'Последняя клавиша: '), /*#__PURE__*/React.createElement("b", null, name(last.code)), last.kind === 'DOWN' ? tx(', down now', ', сейчас нажата') : /*#__PURE__*/React.createElement(React.Fragment, null, tx(', held for ', ', длительность '), /*#__PURE__*/React.createElement("b", null, last.duration), tx(' ms', ' мс')), lastKey?.gap != null && /*#__PURE__*/React.createElement(React.Fragment, null, tx(', after a gap of ', ', пауза перед нажатием '), /*#__PURE__*/React.createElement("b", null, Math.floor(lastKey.gap)), tx(' ms', ' мс')))), /*#__PURE__*/React.createElement(Boog75Findings, {
      keys: view.keys,
      now: now,
      name: name,
      tx: tx,
      seconds: seconds
    }), tested > 0 && missing.length <= 20 && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2",
      "data-testid": "full-missing"
    }, missing.length ? /*#__PURE__*/React.createElement(React.Fragment, null, tx('Not seen yet: ', 'Ещё не нажимались: '), /*#__PURE__*/React.createElement("b", null, missing.map(([c]) => name(c)).join(' · ')), ". ", tx('A reassigned key counts where it is assigned to, so its own place stays empty.', 'Переназначенная клавиша отмечается там, куда назначена, а её собственное место остаётся пустым.')) : tx('All 80 keys have come.', 'Пришли все 80 клавиш.'))), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-3"
    }, tx(`Timing comes from Windows, exact to a few milliseconds. The mark “!” appears only when a key pressed again sooner than ${BOOG75_FAST_MS} ms and a key beside it, one that can pull it, had moved within ${BOOG75_NEAR_MS / 1000} s before. It is a suspicion, not a verdict. Other fast repeats are only counted: with Rapid Trigger at 0.1 mm a trembling finger makes them, and DKS, Mod Tap or SOCD can too. A press longer than ${BOOG75_LONG_MS / 1000} s is shown as a possible stuck key.`, `Время даёт Windows, точность несколько миллисекунд. Знак «!» появляется, только если клавиша снова нажалась раньше чем через ${BOOG75_FAST_MS} мс, а за ${boog75Num('ru', BOOG75_NEAR_MS / 1000)} с до этого двигалась соседняя, которая может её тянуть. Это подозрение, а не приговор. Остальные быстрые повторы только считаются: при Rapid Trigger 0,1 мм их даёт дрожание пальца, а ещё DKS, Mod Tap и SOCD. Нажатие дольше ${BOOG75_LONG_MS / 1000} с показано как возможное залипание.`)), pressed.length > 0 && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg mt-4"
    }, tx('Time of each key, ms', 'Время по клавишам, мс')), /*#__PURE__*/React.createElement("div", {
      className: "mt-2 max-h-48 overflow-auto",
      "data-testid": "full-times"
    }, /*#__PURE__*/React.createElement("table", {
      className: "w-full text-xs text-left",
      style: {
        fontVariantNumeric: 'tabular-nums'
      }
    }, /*#__PURE__*/React.createElement("thead", null, /*#__PURE__*/React.createElement("tr", {
      className: "opacity-75"
    }, [tx('Key', 'Клавиша'), tx('Presses', 'Нажатий'), tx('Last', 'Последнее'), tx('Shortest', 'Самое короткое'), tx('Longest', 'Самое долгое'), tx('Shortest gap', 'Самая короткая пауза'), tx('Fast repeats', 'Быстрых повторов')].map(h => /*#__PURE__*/React.createElement("th", {
      key: h,
      className: "font-normal pr-3 py-1"
    }, h)))), /*#__PURE__*/React.createElement("tbody", null, pressed.map(([c]) => {
      const k = view.keys[c];
      return /*#__PURE__*/React.createElement("tr", {
        key: c,
        "data-testid": `time-${c}`,
        className: k.near ? 'text-amber-400' : ''
      }, [/*#__PURE__*/React.createElement("b", null, name(c)), k.hold, ms(k.last), ms(k.min), ms(k.max), k.minGap === null ? '—' : Math.floor(k.minGap), k.fast].map((v, i) => /*#__PURE__*/React.createElement("td", {
        key: i,
        className: "pr-3 py-1"
      }, v)));
    }))))), /*#__PURE__*/React.createElement(Boog75TesterOptions, {
      tester: tester,
      tx: tx
    }), /*#__PURE__*/React.createElement(Boog75TesterHistory, {
      view: view,
      label: "Full keyboard events",
      tx: tx,
      timed: true
    }), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx('No HID requests or writes. No global logging. Press/Release counts ignore OS auto-repeat.', 'Нет HID-запросов или записей. Нет глобального логирования. Автоповтор ОС исключён.')));
  }

  // Local presets only stage values for the existing verified 0x70 transaction.
  const BOOG75_RT_PRESETS = [{
    name: 'FPS balanced',
    make: '0.5',
    release: '0.2',
    note: 'Responsive starting point for movement keys.'
  }, {
    name: 'FPS sensitive',
    make: '0.2',
    release: '0.1',
    note: 'Very sensitive; accidental input is more likely.'
  }, {
    name: 'Everyday',
    make: '1.5',
    release: '0.5',
    note: 'More travel for deliberate input.'
  }, {
    name: 'Baseline',
    make: '1.0',
    release: '0.3',
    note: 'Matches the original captured settings on this board; not a factory reset.'
  }];
  // The firmware sends no mouse from DKS and Mod Tap, a macro of the PC does (boog75_codes.py, ADVANCED).
  const boog75NoMouse = lang => lang === 'ru' ? 'Кнопок и колеса мыши в списке нет: из DKS и Mod Tap прошивка их не отправляет. Сделайте макрос со щелчком, он появится в конце списка.' : 'Mouse buttons and the wheel are not in the list: the firmware does not send them from DKS and Mod Tap. Make a macro with a click, it appears at the end of the list.';
  function Boog75DksTester({
    actions,
    outputs,
    cardClass,
    buttonClass,
    tx,
    prefix = "DKS",
    context = null
  }) {
    // Print Screen, sound and programs: Windows takes them, a page sees no press of them.
    const lang = React.useContext(Boog75Locale),
      name = window.AetherBoog75UseOutputs(lang, outputs).name;
    const codeOf = c => c === 42 || c >= 166 && c <= 185 ? undefined : Object.entries(window.AetherBoog75DomCodes).find(([, v]) => v === c)?.[0];
    const allowed = [...new Map(actions.filter(r => r.code && codeOf(r.code)).map(r => [codeOf(r.code), name(r.code)])).entries()],
      unseen = actions.filter(r => r.code && !codeOf(r.code)).map(r => name(r.code));
    const tester = useBoog75Tester(allowed),
      {
        view
      } = tester;
    return /*#__PURE__*/React.createElement("div", {
      className: "mt-4 border border-[var(--line)] rounded-xl p-4"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex justify-between items-center"
    }, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg"
    }, tx('Testing Mode', 'Режим тестирования')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: tester.reset
    }, tx(`Clear ${prefix} test`, `Очистить тест ${prefix}`))), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx('Delivered OS key events only. No live depth, no input injection. Focus here; release keys before leaving.', 'Только события клавиш ОС. Не измеряет глубину, не имитирует ввод. Установите фокус здесь; отпустите клавиши перед выходом.')), unseen.length > 0 && /*#__PURE__*/React.createElement("p", {
      role: "note",
      className: "text-sm mt-3",
      "data-testid": "test-unseen"
    }, tx('This test does not see: ', 'Этот тест не видит: '), unseen.join(', '), tx('. Windows takes them itself: press the key and look at what happens.', '. Их забирает сама Windows: нажмите клавишу и посмотрите, что произойдёт.')), /*#__PURE__*/React.createElement("div", {
      tabIndex: 0,
      role: "region",
      "aria-label": `${prefix} test area`,
      onKeyDown: e => tester.record(e, true),
      onKeyUp: e => tester.record(e, false),
      onBlur: tester.interrupt,
      className: "mt-3 border rounded-lg p-4 focus:ring-2 focus:ring-[var(--accent)]"
    }, /*#__PURE__*/React.createElement(Boog75TesterTiles, {
      allowed: allowed,
      view: view,
      tx: tx
    }), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-70 mt-2"
    }, tx('Click here to focus', 'Нажмите здесь для фокуса'))), /*#__PURE__*/React.createElement(Boog75TesterOptions, {
      tester: tester,
      tx: tx
    }), /*#__PURE__*/React.createElement(Boog75TesterHistory, {
      view: view,
      label: `${prefix} events`,
      tx: tx,
      timed: true,
      context: context
    }));
  }
  function Boog75DksPanel({
    dks,
    targets,
    outputs,
    layout,
    busy,
    connected,
    pairLocked,
    extraLocked,
    call,
    cardClass,
    buttonClass,
    managed = false,
    initial = null,
    chosen = null,
    onTarget = null
  }) {
    const lang = React.useContext(Boog75Locale),
      tx = (en, ru) => lang === 'ru' ? ru : en;
    const empty = () => Array.from({
      length: 4
    }, () => ({
      code: 0,
      spans: []
    }));
    const [own, setOwn] = useState(32),
      target = managed ? chosen : own,
      setTarget = managed ? onTarget : setOwn;
    const [shallow, setShallow] = useState(initial?.depths[0] ?? 10),
      [deep, setDeep] = useState(initial?.depths[1] ?? 36),
      [extended, setExtended] = useState(true),
      [actions, setActions] = useState(() => initial?.actions ?? empty()),
      [review, setReview] = useState(null),
      [consent, setConsent] = useState(false),
      [drag, setDrag] = useState(null),
      [editSpan, setEditSpan] = useState(null),
      [message, setMessage] = useState('');
    const asymmetric = !!initial && (initial.depths[0] !== initial.depths[3] || initial.depths[1] !== initial.depths[2]);
    const active = !!dks && ['pending', 'acknowledged', 'clearing'].includes(dks.state);
    useEffect(() => {
      if (active && dks.actions) {
        setTarget(dks.target);
        setShallow(dks.shallow);
        setDeep(dks.deep);
        setExtended(dks.extended);
        setActions(dks.actions);
      }
    }, [dks]);
    const blocked = busy || !connected || !dks || active || pairLocked || extraLocked || !!review;
    const valid = shallow < deep && targets.includes(target) && actions.some(r => r.code && r.spans.length) && actions.every(r => r.code ? !!r.spans.length : !r.spans.length) && new Set(actions.filter(r => r.code).map(r => r.code)).size === actions.filter(r => r.code).length;
    const setRow = (i, patch) => setActions(old => old.map((r, j) => i === j ? {
      ...r,
      ...patch
    } : r));
    const spansFor = (row, a, b) => {
      const prev = actions[row].spans.filter(s => s[0] !== a);
      if (prev.some(s => s[0] <= b && s[1] >= a)) {
        setMessage(tx('Intervals must not overlap.', 'Интервалы не должны пересекаться.'));
        return;
      }
      setMessage('');
      setRow(row, {
        spans: [...prev, [a, b]].sort((x, y) => x[0] - y[0])
      });
    };
    const clickCell = (row, col) => {
      if (blocked || !actions[row].code) return;
      const span = actions[row].spans.find(s => s[0] <= col && s[1] >= col);
      if (span) {
        setRow(row, {
          spans: actions[row].spans.filter(s => s !== span)
        });
        setEditSpan(null);
      } else {
        spansFor(row, col, col);
        setEditSpan([row, col]);
      }
    };
    const stageColors = ['#e9b353', '#df873e', '#55be8a', '#a4ddbe'];
    const depths = [shallow, deep, deep, shallow];
    const label = i => layout.find(k => Number(k.index) === i)?.name || `#${i}`,
      names = window.AetherBoog75UseOutputs(lang, outputs);
    return /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex justify-between flex-wrap gap-2 items-start"
    }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-2xl"
    }, "Dynamic Keystroke (DKS)"), /*#__PURE__*/React.createElement("p", {
      className: "text-sm opacity-75"
    }, managed ? tx('Managed hardware slot · V30', 'Управляемый аппаратный слот · V30') : tx('Hardware slot 0 · experimental · V30 only', 'Аппаратный слот 0 · экспериментально · только V30'))), !managed && /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => {
        setReview(null);
        call('dks_status');
      }
    }, tx('Read DKS journal', 'Прочитать журнал DKS'))), !managed && /*#__PURE__*/React.createElement("div", {
      className: "mt-3 rounded-lg border border-[var(--line)] p-3 flex flex-wrap justify-between items-center gap-2"
    }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-sm"
    }, tx('Local DKS status:', 'Локальный статус DKS:'), " ", dks?.state || 'unavailable', active ? ` · ${label(dks.target)}` : ''), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-70"
    }, tx('Not hardware slot readback. DKS can be combined experimentally with Mod Tap; remove Mod Tap first.', 'Не чтение аппаратного слота. Экспериментально совместим с Mod Tap; сначала удалите Mod Tap.'))), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: !active || busy || !connected || !!review || extraLocked,
      onClick: () => {
        setReview('clear');
        setConsent(false);
      }
    }, tx('Review DKS removal', 'Проверить удаление DKS'))), /*#__PURE__*/React.createElement("div", {
      className: "mt-4 grid grid-cols-1 sm:grid-cols-2 gap-4"
    }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("label", {
      className: "block text-sm"
    }, tx('Physical key', 'Физическая клавиша'), /*#__PURE__*/React.createElement("select", {
      "aria-label": "DKS physical key",
      value: target,
      disabled: blocked,
      onChange: e => setTarget(Number(e.target.value)),
      className: "block w-full bg-black/30 border rounded p-2 mt-1"
    }, targets.map(i => /*#__PURE__*/React.createElement("option", {
      key: i,
      value: i
    }, label(i))))), !managed && /*#__PURE__*/React.createElement("label", {
      className: "flex gap-2 mt-3 text-sm"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: extended,
      disabled: blocked,
      onChange: e => {
        setExtended(e.target.checked);
        if (!e.target.checked) setDeep(36);
      }
    }), tx('Adjust deep depth', 'Регулировка глубины 2/3')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx('Paired depth adjustment was user-tested at 0.8 / 1.9 mm on V30. Both pairs can be adjusted.', 'Регулировка пар проверена пользователем на V30 при 0,8 / 1,9 мм. Обе пары регулируются.'))), /*#__PURE__*/React.createElement("svg", {
      viewBox: "0 0 340 135",
      className: "w-full",
      role: "img",
      "aria-label": "DKS depth graph"
    }, /*#__PURE__*/React.createElement("path", {
      d: "M20 10 L138 118 L202 118 L320 10",
      stroke: "currentColor",
      opacity: ".4",
      fill: "none",
      strokeWidth: "2"
    }), depths.map((d, i) => {
      const x = i < 2 ? 20 + d / 36 * 118 : 320 - d / 36 * 118,
        y = 10 + d / 36 * 108;
      return /*#__PURE__*/React.createElement("g", {
        key: i
      }, /*#__PURE__*/React.createElement("circle", {
        cx: x,
        cy: y,
        r: "10",
        fill: stageColors[i]
      }), /*#__PURE__*/React.createElement("text", {
        x: x,
        y: y + 4,
        fontSize: "11",
        textAnchor: "middle",
        fill: "#14201a"
      }, i + 1));
    }))), /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-1 sm:grid-cols-2 gap-4 mt-4"
    }, /*#__PURE__*/React.createElement("label", {
      className: "text-sm"
    }, tx('Shallow · 1 / 4', 'Малая глубина · 1 / 4'), " ", /*#__PURE__*/React.createElement("b", {
      className: "font-mono"
    }, (shallow / 10).toFixed(1), " mm"), /*#__PURE__*/React.createElement("input", {
      "aria-label": "DKS shallow depth",
      className: "block w-full mt-2",
      type: "range",
      min: "1",
      max: deep - 1,
      step: "1",
      value: shallow,
      disabled: blocked,
      onChange: e => setShallow(+e.target.value)
    })), /*#__PURE__*/React.createElement("label", {
      className: "text-sm"
    }, tx('Deep · 2 / 3', 'Большая глубина · 2 / 3'), " ", /*#__PURE__*/React.createElement("b", {
      className: "font-mono"
    }, (deep / 10).toFixed(1), " mm"), /*#__PURE__*/React.createElement("input", {
      "aria-label": "DKS deep depth",
      className: "block w-full mt-2",
      type: "range",
      min: shallow + 1,
      max: "36",
      step: "1",
      value: deep,
      disabled: blocked || !extended,
      onChange: e => setDeep(+e.target.value)
    }))), /*#__PURE__*/React.createElement("div", {
      className: "mt-4 border border-[var(--line)] rounded-xl p-3 text-sm"
    }, /*#__PURE__*/React.createElement("b", null, tx('Linked depths · 1/4 and 2/3', 'Связанные глубины · 1/4 и 2/3')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-1"
    }, tx('Both pairs are adjustable. V30 hardware tests showed that a deeper stage 3 can delay stage 2, even without a stage 3 action. Release stages also depend on the press sequence.', 'Обе пары регулируются. На V30 более глубокая точка 3 задерживает точку 2 даже без действия в точке 3. Отпускание также зависит от последовательности нажатия.')), asymmetric && /*#__PURE__*/React.createElement("p", {
      className: "mt-2 text-amber-400"
    }, tx('Existing research binding: saving converts it to linked pairs using the displayed press depths. Cancel to keep it unchanged.', 'Исследовательское назначение: сохранение свяжет пары по показанным глубинам нажатия. Отмена оставит его без изменений.'))), /*#__PURE__*/React.createElement("div", {
      className: "mt-5"
    }, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg"
    }, tx('Action timeline', 'Временная шкала действий')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx('Choose an output. Click + for Tap; drag its start to a later stage for Hold. Click a marked stage to remove its interval. Use the end selector as a keyboard-friendly alternative.', 'Выберите действие. Нажмите + для Tap; перетащите начало к более позднему этапу для Hold. Нажатие отмеченного этапа удаляет интервал. Конец также можно выбрать списком.')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, boog75NoMouse(lang)), /*#__PURE__*/React.createElement("div", {
      style: {
        display: 'grid',
        gridTemplateColumns: 'minmax(92px,1fr) repeat(4,minmax(48px,1fr))',
        gap: 6,
        alignItems: 'center'
      },
      className: "mt-4"
    }, /*#__PURE__*/React.createElement("div", {
      className: "text-xs opacity-70"
    }, tx('Bind', 'Назначение')), depths.map((d, i) => /*#__PURE__*/React.createElement("div", {
      key: i,
      className: "text-center text-xs font-mono",
      style: {
        color: stageColors[i]
      }
    }, (d / 10).toFixed(1), " mm", /*#__PURE__*/React.createElement("br", null), i < 2 ? '↓' : '↑', " ", i + 1)), actions.map((r, i) => /*#__PURE__*/React.createElement(React.Fragment, {
      key: i
    }, /*#__PURE__*/React.createElement("select", {
      "aria-label": `DKS action ${i + 1}`,
      className: "bg-black/30 border rounded p-2 min-w-0 text-sm",
      value: r.code,
      disabled: blocked,
      onChange: e => {
        setRow(i, {
          code: +e.target.value,
          spans: +e.target.value ? r.spans : []
        });
        setEditSpan(null);
      }
    }, /*#__PURE__*/React.createElement("option", {
      value: "0"
    }, "\u2014"), names.list), [0, 1, 2, 3].map(j => {
      const span = r.spans.find(s => s[0] <= j && s[1] >= j),
        start = span?.[0] === j,
        end = span?.[1] === j;
      return /*#__PURE__*/React.createElement("button", {
        key: j,
        type: "button",
        "aria-label": `DKS row ${i + 1} stage ${j + 1}`,
        "aria-pressed": !!span,
        disabled: blocked || !r.code,
        draggable: !blocked && !!r.code && (!span || start),
        onDragStart: e => {
          setDrag([i, j]);
          e.dataTransfer.setData('text/plain', `${i}:${j}`);
          e.dataTransfer.effectAllowed = 'move';
        },
        onDragEnd: () => setDrag(null),
        onDragOver: e => {
          if (drag && drag[0] === i && j >= drag[1]) e.preventDefault();
        },
        onDrop: e => {
          e.preventDefault();
          if (drag && drag[0] === i && j >= drag[1]) {
            spansFor(i, drag[1], j);
            setEditSpan([i, drag[1]]);
          }
          setDrag(null);
        },
        onClick: () => clickCell(i, j),
        className: "h-10 border border-[var(--line)] font-mono text-sm",
        style: {
          background: span ? 'var(--accent)' : 'rgba(255,255,255,.04)',
          color: span ? 'var(--accent-fg)' : 'inherit',
          boxShadow: span && !end ? '6px 0 0 var(--accent)' : 'none',
          borderRadius: span ? `${start ? 18 : 2}px ${end ? 18 : 2}px ${end ? 18 : 2}px ${start ? 18 : 2}px` : 8
        }
      }, span ? start && end ? 'Tap' : start ? 'Hold' : end ? 'End' : '—' : '+');
    })))), !blocked && editSpan && actions[editSpan[0]].spans.some(s => s[0] === editSpan[1]) && /*#__PURE__*/React.createElement("label", {
      className: "block text-sm mt-3"
    }, tx('Hold end stage', 'Конец удержания'), /*#__PURE__*/React.createElement("select", {
      "aria-label": "DKS hold end",
      value: "stage-" + actions[editSpan[0]].spans.find(s => s[0] === editSpan[1])[1],
      onChange: e => spansFor(editSpan[0], editSpan[1], Number(e.target.value.slice(6))),
      className: "ml-2 bg-black/30 border rounded p-2"
    }, [0, 1, 2, 3].filter(i => i >= editSpan[1]).map(i => /*#__PURE__*/React.createElement("option", {
      key: i,
      value: "stage-" + i
    }, i + 1)))), /*#__PURE__*/React.createElement("p", {
      className: "text-xs mt-2",
      role: "status"
    }, message)), managed && /*#__PURE__*/React.createElement(window.AetherBoog75ThroughMacro, {
      lang: lang,
      outputs: names,
      codes: actions.map(r => r.code)
    }), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-2 mt-4"
    }, managed ? /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: blocked || !valid,
      onClick: () => call('bindings_apply', 'dks', {
        target,
        depths,
        actions
      }, initial?.id ?? null, true)
    }, tx('Save', 'Сохранить')) : /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: blocked || !valid,
      onClick: () => {
        setReview('apply');
        setConsent(false);
      }
    }, tx('Review DKS', 'Проверить DKS')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: blocked,
      onClick: () => {
        setActions(empty());
        setShallow(10);
        setDeep(36);
        setExtended(true);
        setEditSpan(null);
      }
    }, tx('Reset DKS draft', 'Сбросить черновик DKS')), managed && /*#__PURE__*/React.createElement("span", {
      className: "text-xs text-[var(--text-dim)]"
    }, tx('Let go of all keys before saving.', 'Перед сохранением отпустите все клавиши.'))), review && /*#__PURE__*/React.createElement("div", {
      className: "mt-4 border border-[var(--accent)] rounded-xl p-4"
    }, /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-sm"
    }, review === 'apply' ? `${label(target)} · ${depths.map(x => (x / 10).toFixed(1)).join(' / ')} mm · ${'LINKED 1/4 · 2/3'}` : tx('Restore original keymap; slot data may remain unlinked.', 'Восстановить исходную карту; данные слота могут остаться без привязки.')), /*#__PURE__*/React.createElement("label", {
      className: "flex gap-2 items-start text-sm mt-3"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: consent,
      onChange: e => setConsent(e.target.checked)
    }), review === 'apply' ? tx('Stock advanced bindings and macros are empty, stock configurator closed. I accept experimental slot write and depth/hold behavior.', 'В штатном ПО нет расширенных назначений и макросов, оно закрыто. Подтверждаю экспериментальную запись и непроверенное поведение DKS.') : tx('No external changes. Restore the saved original mapping only.', 'Внешних изменений не было. Восстановить только сохранённую исходную карту.')), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !connected || !consent,
      onClick: () => {
        const op = review;
        setReview(null);
        setConsent(false);
        op === 'apply' ? call('dks_apply', target, shallow, deep, actions, extended, true) : call('dks_clear', true);
      }
    }, review === 'apply' ? tx('Confirm DKS', 'Подтвердить DKS') : tx('Confirm DKS removal', 'Подтвердить удаление DKS')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: () => {
        setReview(null);
        setConsent(false);
      }
    }, tx('Cancel DKS', 'Отмена DKS')))), managed ? /*#__PURE__*/React.createElement("p", {
      role: "note",
      className: "mt-4 border rounded-lg p-3 text-sm"
    }, tx('The keyboard keeps its previous settings until you press Save. Then try it with Test in Current Bindings.', 'До нажатия «Сохранить» клавиатура работает по-прежнему. Потом проверьте кнопкой «Тест» в «Текущих назначениях».')) : dks?.state === 'acknowledged' && connected && !busy ? /*#__PURE__*/React.createElement(Boog75DksTester, {
      key: JSON.stringify(dks),
      actions: dks.actions || [],
      context: dks,
      outputs: outputs,
      cardClass: cardClass,
      buttonClass: buttonClass,
      tx: tx
    }) : /*#__PURE__*/React.createElement("p", {
      className: "mt-4 text-sm"
    }, tx('No confirmed DKS to test.', 'Нет подтверждённого DKS для тестирования.')));
  }
  function Boog75ExtraPanel({
    mt,
    toggle,
    dks,
    locked,
    targets,
    outputs,
    layout,
    busy,
    connected,
    call,
    cardClass,
    buttonClass
  }) {
    const lang = React.useContext(Boog75Locale),
      tx = (en, ru) => lang === 'ru' ? ru : en,
      {
        list
      } = window.AetherBoog75UseOutputs(lang, outputs);
    const active = r => !!r && ['pending', 'acknowledged', 'clearing'].includes(r.state);
    const mtOn = active(mt),
      tgOn = active(toggle),
      dksOn = active(dks);
    const [kind, setKind] = useState('mt'),
      [target, setTarget] = useState(47),
      [hold, setHold] = useState(160),
      [tap, setTap] = useState(65),
      [duration, setDuration] = useState(200),
      [review, setReview] = useState(null),
      [consent, setConsent] = useState(false);
    const own = kind === 'mt' ? mt : toggle,
      ownOn = active(own);
    const blocked = busy || !connected || !mt || !toggle || !dks || locked || mtOn || tgOn || !!review || dksOn && (kind !== 'mt' || dks.state !== 'acknowledged');
    const candidates = targets.filter(i => !dksOn || i !== dks.target);
    const valid = candidates.includes(target) && (kind === 'toggle' || hold !== tap && outputs.some(o => o.code === hold) && outputs.some(o => o.code === tap));
    const label = i => layout.find(k => Number(k.index) === i)?.name || `#${i}`;
    const shownTarget = ownOn ? own.target : target;
    const selector = (title, value, setter) => /*#__PURE__*/React.createElement("label", {
      className: "text-sm"
    }, title, /*#__PURE__*/React.createElement("select", {
      "aria-label": title,
      className: "block w-full bg-black/30 border rounded p-2 mt-1",
      value: value,
      disabled: blocked,
      onChange: e => setter(+e.target.value)
    }, list));
    const reset = () => {
      setReview(null);
      setConsent(false);
    };
    const submit = () => {
      if (!consent || busy || !connected) return;
      const op = review;
      reset();
      if (op === 'clear') call('extra_clear', kind, true);else if (kind === 'mt') call('mt_apply', target, hold, tap, duration, true);else call('toggle_apply', target, true);
    };
    return /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap justify-between items-center gap-2"
    }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-2xl"
    }, "Mod Tap & Toggle Key"), /*#__PURE__*/React.createElement("p", {
      className: "text-sm opacity-75"
    }, tx('V30 · experimental hardware modes', 'V30 · экспериментальные аппаратные режимы'))), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => {
        reset();
        call('socd_status');
      }
    }, tx('Refresh advanced journals', 'Обновить журналы'))), /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-2 gap-3 mt-4"
    }, [['mt', 'Mod Tap', mt], ['toggle', 'Toggle Key', toggle]].map(([k, title, r]) => /*#__PURE__*/React.createElement("button", {
      key: k,
      disabled: busy || !!review,
      "aria-pressed": kind === k,
      onClick: () => {
        setKind(k);
        reset();
      },
      className: buttonClass + ' text-left p-4',
      style: kind === k ? {
        borderColor: 'var(--accent)',
        background: 'color-mix(in srgb,var(--accent) 12%,transparent)'
      } : {}
    }, /*#__PURE__*/React.createElement("span", {
      className: "font-title text-lg block"
    }, title), /*#__PURE__*/React.createElement("span", {
      className: "text-xs opacity-75"
    }, r?.state || 'unavailable', active(r) ? ` · ${label(r.target)}` : '')))), /*#__PURE__*/React.createElement("div", {
      className: "mt-4 grid grid-cols-1 sm:grid-cols-2 gap-4"
    }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("label", {
      className: "text-sm"
    }, tx('Physical key', 'Физическая клавиша'), /*#__PURE__*/React.createElement("select", {
      "aria-label": "Extra physical key",
      className: "block w-full bg-black/30 border rounded p-2 mt-1",
      value: shownTarget,
      disabled: blocked,
      onChange: e => setTarget(+e.target.value)
    }, (ownOn ? targets : candidates).map(i => /*#__PURE__*/React.createElement("option", {
      key: i,
      value: i
    }, label(i))))), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, kind === 'mt' ? tx('Short press sends Tap; long press sends Hold. Current Press/Release is copied into the hardware slot.', 'Короткое нажатие — Tap, долгое — Hold. Текущие Press/Release копируются в слот.') : tx('Toggle the ordinary key on/off. Only the mode byte changes; the full table is verified.', 'Переключение клавиши. Меняется только байт режима, проверяется вся таблица.'))), kind === 'mt' ? /*#__PURE__*/React.createElement("div", {
      className: "space-y-3"
    }, /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-2 gap-3"
    }, selector('Hold', ownOn ? own.hold : hold, setHold), selector('Tap', ownOn ? own.tap : tap, setTap)), /*#__PURE__*/React.createElement("label", {
      className: "block text-sm"
    }, tx('Hold Duration', 'Длительность удержания'), " ", /*#__PURE__*/React.createElement("b", {
      className: "font-mono"
    }, ownOn ? own.duration : duration, " ms"), /*#__PURE__*/React.createElement("input", {
      "aria-label": "Hold Duration",
      className: "block w-full mt-2",
      type: "range",
      min: "10",
      max: "1000",
      step: "10",
      value: ownOn ? own.duration : duration,
      disabled: blocked,
      onChange: e => setDuration(+e.target.value)
    }))) : /*#__PURE__*/React.createElement("div", {
      className: "border rounded-xl p-4"
    }, /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-sm"
    }, "0x02 \u2192 0x04"), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, tx('Release and untoggle the key before removal.', 'Перед удалением отпустите и выключите клавишу.')))), dksOn && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-4 border rounded-lg p-3"
    }, tx('Combined experiment: DKS slot 0 + Mod Tap slot 1 on different keys. Remove Mod Tap first.', 'Совместный эксперимент: DKS в слоте 0 + Mod Tap в слоте 1 на разных клавишах. Сначала удалите Mod Tap.')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-3"
    }, tx('Local journal only. Hardware behavior needs testing; no slot erase.', 'Только локальный журнал. Требуется аппаратный тест; слот не стирается.')), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-2 mt-4"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: blocked || !valid,
      onClick: () => {
        setReview('apply');
        setConsent(false);
      }
    }, tx(kind === 'mt' ? 'Review Mod Tap' : 'Review Toggle Key', kind === 'mt' ? 'Проверить Mod Tap' : 'Проверить Toggle Key')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: !ownOn || busy || !connected || !!review,
      onClick: () => {
        setReview('clear');
        setConsent(false);
      }
    }, tx(kind === 'mt' ? 'Review Mod Tap removal' : 'Review Toggle removal', kind === 'mt' ? 'Проверить удаление Mod Tap' : 'Проверить удаление Toggle'))), review && /*#__PURE__*/React.createElement("div", {
      className: "mt-4 border border-[var(--accent)] rounded-xl p-4"
    }, /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-sm"
    }, label(shownTarget), " \xB7 ", kind === 'mt' ? 'Mod Tap' : 'Toggle Key'), /*#__PURE__*/React.createElement("label", {
      className: "flex gap-2 items-start text-sm mt-3"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: consent,
      onChange: e => setConsent(e.target.checked)
    }), review === 'apply' ? tx('Stock configurator closed; no external bindings or macros. I accept the experimental hardware write.', 'Штатный конфигуратор закрыт; внешних назначений и макросов нет. Подтверждаю экспериментальную запись.') : tx('No external changes. Key released and untoggled; restore the saved configuration.', 'Внешних изменений не было. Клавиша отпущена и выключена; восстановить конфигурацию.')), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !connected || !consent,
      onClick: submit
    }, tx(review === 'apply' ? kind === 'mt' ? 'Confirm Mod Tap' : 'Confirm Toggle Key' : kind === 'mt' ? 'Confirm Mod Tap removal' : 'Confirm Toggle removal', review === 'apply' ? 'Подтвердить запись' : 'Подтвердить удаление')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: reset
    }, tx('Cancel advanced operation', 'Отмена операции')))), own?.state === 'acknowledged' && connected && !busy ? kind === 'mt' ? /*#__PURE__*/React.createElement(Boog75DksTester, {
      prefix: "Mod Tap",
      key: `mt-${ownOn ? own.hold : hold}-${ownOn ? own.tap : tap}`,
      actions: [{
        code: ownOn ? own.hold : hold
      }, {
        code: ownOn ? own.tap : tap
      }],
      outputs: outputs,
      cardClass: cardClass,
      buttonClass: buttonClass,
      tx: tx
    }) : /*#__PURE__*/React.createElement(Boog75EventTester, {
      prefix: "Toggle",
      key: `toggle-${shownTarget}`,
      testKeys: [[layout.find(k => Number(k.index) === shownTarget)?.code, label(shownTarget)]].filter(k => k[0]),
      buttonClass: buttonClass,
      cardClass: cardClass
    }) : /*#__PURE__*/React.createElement("p", {
      className: "mt-4 text-sm"
    }, tx('No confirmed binding to test.', 'Нет подтверждённого назначения для теста.')));
  }
  function Boog75ManagedPanel({
    managed,
    targets,
    pairTargets,
    outputs,
    layout,
    busy,
    connected,
    call,
    cardClass,
    buttonClass
  }) {
    const lang = React.useContext(Boog75Locale),
      tx = (en, ru) => lang === 'ru' ? ru : en,
      t = s => boog75Translate(lang, s);
    const [draft, setDraft] = useState(null),
      [target, setTarget] = useState(32),
      [pair, setPair] = useState([46, 48]),
      [pick, setPick] = useState(0),
      [priority, setPriority] = useState(0),
      [alt, setAlt] = useState(true),
      [hold, setHold] = useState(160),
      [tap, setTap] = useState(65),
      [duration, setDuration] = useState(400),
      [review, setReview] = useState(null),
      [serial, setSerial] = useState(0); // review: a question that waits for its one answer
    const records = managed?.records || [],
      off = managed?.off || [],
      legacy = managed?.legacy || [],
      pending = managed?.pending;
    const listed = [...records.map(r => ({
      r,
      on: true
    })), ...off.map(r => ({
      r,
      on: false
    }))]; // those that are off are only on this PC, their numbers are their own
    const testRecord = draft?.kind === 'test' ? records.find(r => r.id === draft.id) : null;
    const names = {
      dks: 'Dynamic Keystroke (DKS)',
      mt: 'Mod Tap',
      toggle: 'Toggle Key',
      socd: 'SOCD / Snap Tap',
      rs: 'Rappy Snappy'
    };
    const label = i => layout.find(k => Number(k.index) === i)?.name || `#${i}`;
    const outs = window.AetherBoog75UseOutputs(lang, outputs, JSON.stringify([records, off])),
      output = outs.name;
    const keysOf = r => r.pair || [r.target];
    const pairKind = k => k === 'socd' || k === 'rs',
      unknown = r => !!managed?.pair_unknown && pairKind(r.kind);
    const owned = new Set(draft?.off ? [] : records.filter(r => r.id !== draft?.id).flatMap(keysOf));
    const candidates = targets.filter(i => !owned.has(i)),
      pairCandidates = pairTargets.filter(i => !owned.has(i));
    const disabled = busy || !connected || !managed || pending || legacy.length > 0;
    const reset = () => setReview(null);
    const close = () => {
      setDraft(null);
      reset();
    };
    const start = (kind, r = null, isOff = false) => {
      const used = new Set(isOff ? [] : records.filter(x => x.id !== r?.id).flatMap(keysOf));
      const c = targets.filter(i => !used.has(i)),
        pc = pairTargets.filter(i => !used.has(i));
      setDraft({
        kind,
        id: r?.id ?? null,
        initial: r,
        off: isOff
      });
      setSerial(x => x + 1);
      setTarget(r?.target ?? (c.includes(kind === 'mt' || kind === 'toggle' ? 47 : 32) ? kind === 'mt' || kind === 'toggle' ? 47 : 32 : c[0]));
      setPair(r?.pair ?? (pc.includes(46) && pc.includes(48) ? [46, 48] : pc.slice(0, 2)));
      setPriority(r?.priority ?? 0);
      setAlt(r?.alternative ?? true);
      setHold(r?.hold ?? 160);
      setTap(r?.tap ?? 65);
      setDuration(r?.duration ?? 400);
      setPick(0);
      reset();
    };
    const submit = async (...args) => {
      const ok = await call(...args);
      if (ok) close();else reset();
      return ok;
    };
    const store = draft?.off ? (_, ...args) => submit('bindings_off_save', ...args) : submit; // one that is off is changed on this PC only
    // Why one that is off cannot be switched on now. The program itself knows more, this is what the window can see.
    const busyKey = r => {
      const keys = keysOf(r).filter(i => records.some(x => keysOf(x).includes(i)));
      return keys.length ? tx(`Another assignment is on for ${keys.map(label).join(' / ')}. Switch it off first.`, `Для ${keys.map(label).join(' / ')} включено другое назначение. Сначала выключите его.`) : pairKind(r.kind) && records.some(x => pairKind(x.kind)) ? tx('Only one pair can be on. Switch the other pair off first.', 'Включена может быть только одна пара. Сначала выключите другую.') : '';
    };
    const setPairKey = i => {
      if (!pairCandidates.includes(i)) return;
      if (pair[1 - pick] === i) {
        setPick(1 - pick);
        return;
      }
      setPair(old => old.map((v, n) => n === pick ? i : v));
      setPick(1 - pick);
    };
    const choose = (title, value, setter, choices) => /*#__PURE__*/React.createElement("label", {
      className: "text-sm block"
    }, title, /*#__PURE__*/React.createElement("select", {
      "aria-label": title,
      value: value ?? '',
      disabled: disabled || !!review,
      onChange: e => setter(+e.target.value),
      className: "block w-full bg-black/30 border rounded p-2 mt-1"
    }, Array.isArray(choices) ? choices.map(([v, l]) => /*#__PURE__*/React.createElement("option", {
      key: v,
      value: v
    }, l)) : choices));
    const options = () => pairKind(draft.kind) ? {
      pair,
      priority: draft.kind === 'rs' ? 0 : priority,
      alternative: draft.kind === 'rs' ? false : alt
    } : draft.kind === 'mt' ? {
      target,
      hold,
      tap,
      duration
    } : {
      target
    };
    const valid = draft && (pairKind(draft.kind) ? pair.length === 2 && pair[0] !== pair[1] && pair.every(i => pairCandidates.includes(i)) : candidates.includes(target) && (draft.kind !== 'mt' || hold !== tap));
    const noSpare = managed?.slot_usage?.available?.length === 0;
    const available = kind => !disabled && !review && records.length < managed.limit && (!['dks', 'mt'].includes(kind) || !noSpare) && (pairKind(kind) ? !records.some(r => pairKind(r.kind)) && pairTargets.filter(i => !records.flatMap(keysOf).includes(i)).length >= 2 : targets.some(i => !records.flatMap(keysOf).includes(i)));
    const short = {
      dks: 'DKS',
      mt: 'MT',
      toggle: 'Toggle',
      socd: 'SOCD',
      rs: 'Rappy'
    };
    const about = {
      rs: tx('Watches two keys and keeps the one pressed deeper.', 'Следит за двумя клавишами и оставляет ту, что нажата глубже.'),
      socd: tx('Watches two keys and decides which one counts when both are held.', 'Следит за двумя клавишами и решает, какая работает, когда нажаты обе.'),
      dks: tx('Up to four actions on one key at different depths.', 'До четырёх действий на одной клавише на разной глубине.'),
      mt: tx('One action for a short press, another for a hold.', 'Короткое нажатие делает одно, удержание другое.'),
      toggle: tx('A press turns the key on, the next one turns it off.', 'Нажатие включает клавишу, следующее выключает.')
    };
    const recordOf = i => records.find(r => keysOf(r).includes(i));
    const picking = draft && draft.kind !== 'test' && !review && !disabled; // also for an assignment that is changed: it may move to another key
    const chosenKeys = new Set(!draft ? [] : draft.kind === 'test' ? testRecord ? keysOf(testRecord) : [] : pairKind(draft.kind) ? pair : [target]);
    const pressKey = i => {
      const r = recordOf(i);
      if (picking) {
        if (pairKind(draft.kind)) setPairKey(i);else if (candidates.includes(i)) setTarget(i);
      } else if (!draft && r && !disabled && !review) {
        setDraft({
          kind: 'test',
          initial: r,
          id: r.id
        });
        reset();
      }
    };
    const hint = !managed ? tx('Read local status to continue.', 'Прочитайте локальный статус.') : picking ? pairKind(draft.kind) ? `${tx('Choose Key', 'Выберите клавишу')} ${pick + 1}` : tx('Choose the key on the keyboard', 'Выберите клавишу на схеме') : records.length ? tx('Click a key with an assignment to test it', 'Щёлкните клавишу с назначением, чтобы проверить её') : tx('Choose below what to add', 'Выберите ниже, что добавить');
    return /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(window.AetherBoog75Board, {
      layout: layout,
      label: tx('Keyboard', 'Клавиатура'),
      busy: busy,
      selected: chosenKeys,
      onKey: pressKey,
      view: i => {
        const found = recordOf(i),
          r = draft && draft.kind !== 'test' && !draft.off && found?.id === draft.id ? undefined : found,
          free = picking && (pairKind(draft.kind) ? pairCandidates : candidates).includes(i);
        return {
          label: `Physical ${label(i)}`,
          main: r ? short[r.kind] : pairKind(draft?.kind) && pair.includes(i) && picking ? pair.indexOf(i) + 1 : null,
          tone: r ? .7 : undefined,
          dim: !!picking && !free,
          disabled: picking ? !free : !r
        };
      }
    }), /*#__PURE__*/React.createElement("p", {
      className: "a2-hint"
    }, hint), draft && /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex items-center justify-between gap-3"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-xl"
    }, draft.kind === 'test' ? tx('Testing Mode', 'Режим тестирования') : draft.id != null ? draft.off ? tx('Edit binding, it stays off', 'Изменить назначение, оно останется выключенным') : tx('Edit binding', 'Изменить назначение') : tx('New binding', 'Новое назначение'), " \xB7 ", names[draft.initial?.kind || draft.kind]), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: close
    }, tx('Close editor', 'Закрыть редактор'))), draft.kind === 'test' ? !testRecord || disabled ? /*#__PURE__*/React.createElement("p", {
      role: "status",
      className: "mt-4 text-sm"
    }, tx('Test unavailable: confirm the binding and resolve any pending operation.', 'Тест недоступен: подтвердите назначение и завершите прерванные операции.')) : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "mt-3 border border-[var(--line)] rounded-lg p-3 text-sm"
    }, /*#__PURE__*/React.createElement("b", null, tx('Applied binding · local journal', 'Применённое назначение · локальный журнал')), /*#__PURE__*/React.createElement("p", null, keysOf(testRecord).map(label).join(' / '), " \xB7 ", names[testRecord.kind], testRecord.slot != null ? ` · Slot ${testRecord.slot}` : ''), testRecord.kind === 'dks' && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("p", {
      className: "font-mono"
    }, testRecord.depths.map(x => (x / 10).toFixed(1)).join(' / '), " mm"), /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-xs"
    }, testRecord.actions.filter(r => r.code).map(r => `${output(r.code)}: ${r.spans.map(([a, b]) => a === b ? `Tap ${a + 1}` : `Hold ${a + 1}–${b + 1}`).join(', ')}`).join(' · '))), testRecord.kind === 'mt' && /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-xs"
    }, "Tap ", output(testRecord.tap), " \xB7 Hold ", output(testRecord.hold), " \xB7 ", testRecord.duration, " ms"), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-1"
    }, tx('Tests OS output of the last acknowledged binding, not live slot contents. Editing requires confirmation and a new test.', 'Тестирует события ОС последнего подтверждённого назначения, не содержимое слота. После изменения требуется подтверждение и новый тест.'))), ['dks', 'mt'].includes(testRecord.kind) ? /*#__PURE__*/React.createElement(Boog75DksTester, {
      key: JSON.stringify(testRecord),
      prefix: testRecord.kind === 'mt' ? 'Mod Tap' : 'DKS',
      context: testRecord,
      actions: testRecord.actions || [{
        code: testRecord.hold
      }, {
        code: testRecord.tap
      }],
      outputs: outputs,
      cardClass: cardClass,
      buttonClass: buttonClass,
      tx: tx
    }) : /*#__PURE__*/React.createElement(Boog75EventTester, {
      key: JSON.stringify(testRecord),
      context: testRecord,
      testKeys: keysOf(testRecord).map(i => [layout.find(k => Number(k.index) === i)?.code, label(i)]).filter(x => x[0]),
      cardClass: cardClass,
      buttonClass: buttonClass
    })) : draft.kind === 'dks' ? /*#__PURE__*/React.createElement(Boog75DksPanel, {
      key: serial,
      managed: true,
      initial: draft.initial,
      chosen: target,
      onTarget: setTarget,
      dks: {
        state: 'unknown'
      },
      targets: candidates,
      outputs: outputs,
      layout: layout,
      busy: busy,
      connected: !disabled,
      pairLocked: false,
      extraLocked: false,
      call: store,
      cardClass: "mt-3",
      buttonClass: buttonClass
    }) : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-1 sm:grid-cols-2 gap-3 mt-4"
    }, pairKind(draft.kind) ? /*#__PURE__*/React.createElement(React.Fragment, null, choose(tx('Key 1', 'Клавиша 1'), pair[0], v => setPair([v, pair[1]]), pairCandidates.map(i => [i, label(i)])), choose(tx('Key 2', 'Клавиша 2'), pair[1], v => setPair([pair[0], v]), pairCandidates.map(i => [i, label(i)]))) : choose(tx('Physical key', 'Физическая клавиша'), target, setTarget, candidates.map(i => [i, label(i)])), draft.kind === 'mt' && /*#__PURE__*/React.createElement(React.Fragment, null, choose('Hold', hold, setHold, outs.list), choose('Tap', tap, setTap, outs.list), /*#__PURE__*/React.createElement("label", {
      className: "text-sm"
    }, tx('Hold Duration', 'Длительность удержания'), " \xB7 ", duration, " ms", /*#__PURE__*/React.createElement("input", {
      "aria-label": "Hold Duration",
      type: "range",
      min: "10",
      max: "1000",
      step: "10",
      value: duration,
      disabled: disabled || !!review,
      onChange: e => setDuration(+e.target.value),
      className: "block w-full"
    }))), draft.kind === 'socd' && /*#__PURE__*/React.createElement(React.Fragment, null, choose(tx('Priority', 'Приоритет'), priority, setPriority, ['Last Input Priority', 'Absolute Priority — Key 1', 'Absolute Priority — Key 2', 'Neutral'].map((v, i) => [i, t(v)])), /*#__PURE__*/React.createElement("label", {
      className: "flex items-center gap-2 text-sm"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: alt,
      disabled: disabled || !!review,
      onChange: e => setAlt(e.target.checked)
    }), t('Alternative Fully Pressed Behaviour')))), draft.kind === 'socd' && /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)] mt-3"
    }, alt ? tx('On: once both keys are pressed all the way down, both count as held.', 'Включено: когда обе клавиши нажаты до упора, обе считаются нажатыми.') : tx('Off: while both keys are held, the priority decides even at the very bottom.', 'Выключено: пока держите обе клавиши, решает приоритет, даже если они нажаты до упора.')), draft.kind === 'mt' && /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-[var(--text-dim)] mt-3"
    }, boog75NoMouse(lang)), draft.kind === 'mt' && /*#__PURE__*/React.createElement(window.AetherBoog75ThroughMacro, {
      lang: lang,
      outputs: outs,
      codes: [hold, tap]
    }), pairKind(draft.kind) && /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-2 mt-4"
    }, [0, 1].map(i => /*#__PURE__*/React.createElement("button", {
      className: buttonClass + (pick === i ? ' ring-2 ring-[var(--accent)]' : ''),
      key: i,
      "aria-pressed": pick === i,
      disabled: !!review,
      onClick: () => setPick(i)
    }, tx('Key', 'Клавиша'), " ", i + 1, ": ", label(pair[i])))), /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)] mt-3"
    }, about[draft.kind]), pairKind(draft.kind) && records.some(r => r.id !== draft.id) && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3",
      style: {
        color: '#e9b353'
      }
    }, tx('Pair coexistence is experimental. Slot contents cannot be read back; retest other active bindings after this operation.', 'Совместимость пары экспериментальна. Содержимое слотов не читается; проверьте остальные назначения после операции.')), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3 mt-4"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: disabled || !valid,
      onClick: () => store('bindings_apply', draft.kind, options(), draft.id, true)
    }, tx('Save', 'Сохранить')), /*#__PURE__*/React.createElement("span", {
      className: "text-xs text-[var(--text-dim)]"
    }, tx('Let go of all keys before saving.', 'Перед сохранением отпустите все клавиши.'))))), /*#__PURE__*/React.createElement("div", {
      className: "a2-cards two"
    }, /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, tx('Add an assignment', 'Добавить назначение')), /*#__PURE__*/React.createElement("div", {
      className: "grid gap-2 mt-3"
    }, ['rs', 'socd', 'dks', 'mt', 'toggle'].map(k => /*#__PURE__*/React.createElement("button", {
      key: k,
      className: buttonClass + ' text-left',
      disabled: !available(k),
      "aria-label": `Add ${names[k]}`,
      onClick: () => start(k)
    }, /*#__PURE__*/React.createElement("b", null, names[k]), /*#__PURE__*/React.createElement("span", {
      className: "block text-xs text-[var(--text-dim)]"
    }, about[k]))))), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-2 justify-between items-center"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-xl"
    }, tx('Current Bindings', 'Текущие назначения')), /*#__PURE__*/React.createElement("span", {
      className: "font-mono text-sm"
    }, records.length, " / ", managed?.limit ?? 20, off.length > 0 && ` · ${tx('off', 'выключено')}: ${off.length}`)), /*#__PURE__*/React.createElement("div", {
      className: "h-1.5 rounded-full bg-white/10 mt-3 overflow-hidden"
    }, /*#__PURE__*/React.createElement("div", {
      className: "h-full",
      style: {
        background: 'var(--accent)',
        width: `${records.length / 20 * 100}%`
      }
    })), /*#__PURE__*/React.createElement("details", {
      className: "mt-3 text-sm"
    }, /*#__PURE__*/React.createElement("summary", {
      className: "cursor-pointer text-[var(--text-dim)]"
    }, tx('Slots and limits', 'Слоты и ограничения')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-3"
    }, tx('Local journal, not hardware slot readback. Up to 20 entries is the stock software limit; slots beyond 1 and mixed modes are experimental. Never use older versions after creating or migrating managed bindings.', 'Локальный журнал, не чтение слотов. 20 — лимит штатного ПО; слоты выше 1 и смешанные режимы экспериментальны. После создания или переноса назначений не используйте старые версии.')), managed?.slot_usage && /*#__PURE__*/React.createElement("div", {
      className: "mt-3 grid grid-cols-2 sm:grid-cols-4 gap-2"
    }, [['Linked', 'Привязаны', managed.slot_usage.linked], ['Available', 'Доступны', managed.slot_usage.available], ['Quarantined', 'Изолированы', managed.slot_usage.quarantined], ['Reserved', 'Зарезервированы', managed.slot_usage.reserved]].map(([en, ru, slots]) => /*#__PURE__*/React.createElement("div", {
      key: en,
      className: "border border-[var(--line)] rounded-lg p-3"
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75"
    }, tx(en, ru)), /*#__PURE__*/React.createElement("b", {
      className: "font-mono text-xl"
    }, slots.length)))), /*#__PURE__*/React.createElement("p", {
      className: "text-xs mt-2 opacity-80"
    }, tx('New DKS and Mod Tap assignments use slots 0–14. A write also touches the next slot.', 'Для новых DKS и Mod Tap используются слоты 0–14. Запись затрагивает и следующий слот.'))), !!managed?.slot_usage?.protected?.length && /*#__PURE__*/React.createElement("p", {
      className: "text-xs mt-2"
    }, tx('Skipped to protect neighbors', 'Пропущены для защиты соседних слотов'), " \xB7 ", managed.slot_usage.protected.join(', ')), !!managed?.slot_usage?.outside?.length && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "text-xs mt-2 text-amber-400"
    }, tx('Existing slots beyond the saved range. Persistence uncertain.', 'Старые назначения за границей сохранения. После перезапуска могут потеряться.'), " \xB7 ", managed.slot_usage.outside.join(', ')), noSpare && /*#__PURE__*/React.createElement("p", {
      className: "text-xs mt-2 text-amber-400"
    }, tx('No writable spare slot for DKS or Mod Tap.', 'Нет доступного резервного слота для DKS или Mod Tap.')), !!managed?.uncertain_slots?.length && /*#__PURE__*/React.createElement("p", {
      className: "mt-3 text-sm",
      style: {
        color: '#e9b353'
      }
    }, tx('Quarantined slots (not reused):', 'Изолированные слоты (не используются повторно):'), " ", managed.uncertain_slots.join(', '), ". ", tx('Recovery unlinks slots, not erases them.', 'Восстановление отвязывает слоты, но не стирает их.')), managed?.initialized && records.length > 0 && !pending && /*#__PURE__*/React.createElement("div", {
      className: "mt-3 border rounded-xl p-3"
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('Firmware reset or stale journal? Resync adopts the current ordinary keymap and trigger table, archives the old local journal, and quarantines its slots. No hardware settings are written.', 'После перепрошивки или при устаревшем журнале: программа примет текущую карту и пороги, уберёт старый журнал в архив и отложит его слоты. В клавиатуру ничего не пишется.')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-2',
      disabled: busy || !connected || !!review,
      onClick: () => {
        setDraft(null);
        setReview({
          op: 'resync'
        });
      }
    }, tx('Resync after firmware', 'Сверить после прошивки')), review?.op === 'resync' && /*#__PURE__*/React.createElement("div", {
      className: "mt-3"
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('Do this only if SOCD, Rappy Snappy, macros and advanced modes are off in the stock configurator, and it is closed. Let go of all keys. The old local bindings go to the archive.', 'Делайте это, только если в штатном конфигураторе SOCD, Rappy Snappy, макросы и расширенные режимы выключены, а сам он закрыт. Отпустите все клавиши. Старый журнал уйдёт в архив.')), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !connected,
      onClick: () => submit('bindings_resync', true)
    }, tx('Confirm resync', 'Подтвердить сверку')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: reset
    }, tx('Cancel', 'Отмена'))))), !managed && /*#__PURE__*/React.createElement("p", {
      className: "mt-3 text-sm"
    }, tx('Read local status to continue.', 'Прочитайте локальный статус.')), managed && !legacy.length && !listed.length && !pending && /*#__PURE__*/React.createElement("p", {
      className: "mt-4 opacity-75"
    }, tx('No managed bindings yet.', 'Нет управляемых назначений.')), legacy.length > 0 && /*#__PURE__*/React.createElement("div", {
      className: "border rounded-xl p-3 mt-3"
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('Older journal detected. Migrate acknowledged records without writing hardware, or recover an interrupted legacy operation first.', 'Найден старый журнал. Перенесите подтверждённые назначения без записи в устройство или сначала восстановите прерванную старую операцию.')), legacy.map(r => /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-xs mt-1",
      key: r.kind
    }, r.kind, " \xB7 ", r.state)), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-3',
      disabled: busy || !connected || !managed.migration_allowed || !!review,
      onClick: () => {
        setReview({
          op: 'migrate'
        });
      }
    }, tx('Migrate', 'Перенести')), !managed.migration_allowed && /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-3 ml-2',
      disabled: busy,
      onClick: () => call('socd_status')
    }, tx('Read legacy journals', 'Прочитать старые журналы'))), pending && /*#__PURE__*/React.createElement("div", {
      className: "border rounded-xl p-3 mt-3",
      style: {
        borderColor: '#e9b353'
      }
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('Interrupted operation. No new writes until recovery. Recovery restores the previous known map/table and pair command when needed.', 'Операция прервана. Новые записи заблокированы до восстановления прежней карты, таблицы и при необходимости парной команды.')), managed.pending_detail && /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-xs mt-2"
    }, tx('Interrupted:', 'Прервано:'), " ", managed.pending_detail.desired?.kind || managed.pending_detail.previous?.kind, " \xB7 ", (managed.pending_detail.desired?.pair || managed.pending_detail.previous?.pair || [managed.pending_detail.desired?.target ?? managed.pending_detail.previous?.target]).map(label).join(' / '), managed.pending_detail.desired?.slot != null ? ' · Slot ' + managed.pending_detail.desired.slot : ''), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-3',
      disabled: busy || !connected || !!review,
      onClick: () => {
        setReview({
          op: 'recover'
        });
      }
    }, tx('Recover', 'Восстановить'))), /*#__PURE__*/React.createElement("div", {
      className: "grid gap-2 mt-4"
    }, listed.map(({
      r,
      on
    }) => {
      const keys = keysOf(r).map(label).join(' / '),
        why = on ? '' : busyKey(r),
        asked = review?.op === 'remove' && review.on === on && review.r.id === r.id;
      return /*#__PURE__*/React.createElement("div", {
        key: (on ? 'on' : 'off') + r.id,
        "data-testid": on ? 'binding' : 'binding-off',
        className: "border border-[var(--line)] rounded-xl p-3 flex flex-wrap items-center gap-3"
      }, /*#__PURE__*/React.createElement(window.AetherBoog75Switch, {
        label: `${tx('On', 'Включено')}: ${keys}`,
        checked: on,
        disabled: disabled || !!review || !!draft || !!why,
        onChange: to => submit('bindings_switch', r.id, to, true)
      }), /*#__PURE__*/React.createElement("span", {
        className: "font-title text-xl rounded-lg border border-[var(--line)] min-w-14 text-center p-2",
        style: on ? {
          background: 'color-mix(in srgb,var(--accent) 12%,transparent)'
        } : {
          opacity: .55
        }
      }, keys), /*#__PURE__*/React.createElement("div", {
        className: "flex-1 min-w-32",
        style: on ? undefined : {
          opacity: .7
        }
      }, /*#__PURE__*/React.createElement("p", {
        className: "font-title text-lg"
      }, names[r.kind]), /*#__PURE__*/React.createElement("p", {
        className: "font-mono text-xs opacity-75"
      }, r.kind === 'dks' ? `${on ? `Slot ${r.slot} · ` : ''}${r.depths.map(x => (x / 10).toFixed(1)).join(' / ')} mm` : r.kind === 'mt' ? `${on ? `Slot ${r.slot} · ` : ''}${output(r.tap)} / ${output(r.hold)} · ${r.duration} ms` : r.kind === 'socd' ? `${t(['Last Input Priority', 'Absolute Priority — Key 1', 'Absolute Priority — Key 2', 'Neutral'][r.priority])} · ALT ${r.alternative ? 'ON' : 'OFF'}` : r.kind === 'rs' ? tx('Depth priority', 'Глубже нажатая клавиша') : tx('Press on, press off', 'Нажатие включает и выключает')), !on && /*#__PURE__*/React.createElement("p", {
        className: "text-sm mt-1"
      }, tx('Off. The keyboard does not have it.', 'Выключено. В клавиатуре его нет.'), " ", why), on && unknown(r) && /*#__PURE__*/React.createElement("p", {
        className: "text-sm text-amber-400 mt-1",
        "data-testid": "pair-unknown"
      }, tx('Not known whether it works: the keyboard was reset and does not tell about pairs. Set it again.', 'Неизвестно, действует ли: клавиатуру сбросили, а о парах она не сообщает. Задайте заново.'))), on && /*#__PURE__*/React.createElement("button", {
        className: buttonClass,
        "aria-label": `Test ${keys}`,
        disabled: disabled || !!review,
        onClick: () => {
          setDraft({
            kind: 'test',
            initial: r,
            id: r.id
          });
          reset();
        }
      }, tx('Test', 'Тест')), /*#__PURE__*/React.createElement("button", {
        className: buttonClass + (on && unknown(r) ? ' go' : ''),
        "aria-label": `Edit ${keys}`,
        disabled: disabled || !!review || on && ['dks', 'mt'].includes(r.kind) && noSpare,
        onClick: () => start(r.kind, r, !on)
      }, on && unknown(r) ? tx('Set again', 'Задать заново') : tx('Edit', 'Изменить')), asked ? /*#__PURE__*/React.createElement("div", {
        "data-testid": "remove-sure",
        className: "w-full flex flex-wrap items-center gap-2"
      }, /*#__PURE__*/React.createElement("span", {
        className: "text-sm mr-auto"
      }, on ? tx('Remove it for good? To keep it for later, switch it off. Let go of all keys first.', 'Удалить совсем? Чтобы оно осталось на потом, выключите его. Сначала отпустите все клавиши.') : tx('Remove it from the list for good?', 'Убрать из списка совсем?'), on && pairKind(r.kind) && records.length > 1 && /*#__PURE__*/React.createElement("span", {
        className: "block text-xs",
        style: {
          color: '#e9b353'
        }
      }, tx('Afterwards test the other assignments: whether removing a pair touches them is not checked on a keyboard.', 'После этого проверьте остальные назначения: не проверено на клавиатуре, не задевает ли их удаление пары.'))), /*#__PURE__*/React.createElement("button", {
        className: buttonClass + ' go',
        disabled: busy || !connected,
        onClick: () => submit(on ? 'bindings_remove' : 'bindings_off_remove', r.id, true)
      }, tx('Yes, remove', 'Да, удалить')), /*#__PURE__*/React.createElement("button", {
        className: buttonClass,
        onClick: reset
      }, tx('Cancel', 'Отмена'))) : /*#__PURE__*/React.createElement("button", {
        className: buttonClass,
        "aria-label": `Remove ${keys}`,
        disabled: disabled || !!review,
        onClick: () => {
          setDraft(null);
          setReview({
            op: 'remove',
            r,
            on
          });
        }
      }, tx('Remove', 'Удалить')));
    })), review && ['migrate', 'recover'].includes(review.op) && /*#__PURE__*/React.createElement("div", {
      className: "mt-4 rounded-xl border border-[var(--accent)] p-4"
    }, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg"
    }, review.op === 'migrate' ? tx('Migrate local journals', 'Перенести локальные журналы') : tx('Recover previous state', 'Восстановить прежнее состояние')), /*#__PURE__*/React.createElement("p", {
      className: "mt-3 text-sm"
    }, tx('Let go of all keys and close other configurators. Afterwards test all assignments.', 'Отпустите все клавиши и закройте другие конфигураторы. Потом проверьте все назначения.')), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: busy || !connected,
      onClick: () => submit(review.op === 'migrate' ? 'bindings_migrate' : 'bindings_recover', true)
    }, review.op === 'migrate' ? tx('Yes, migrate', 'Да, перенести') : tx('Yes, recover', 'Да, восстановить')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: reset
    }, tx('Cancel', 'Отмена')))))));
  }

  // Read-only profile diff. Never reads or writes the device from this component.
  function Boog75ProfileDiff({
    preview: p,
    lang,
    keyLabel,
    output,
    effects
  }) {
    const [all, setAll] = useState(false),
      tx = (en, ru) => lang === 'ru' ? ru : en;
    const canonical = v => Array.isArray(v) ? v.map(canonical) : v && typeof v === 'object' ? Object.fromEntries(Object.keys(v).sort().map(k => [k, canonical(v[k])])) : v;
    const same = (a, b) => JSON.stringify(canonical(a)) === JSON.stringify(canonical(b));
    const identity = r => (r.pair || [r.target]).slice().sort((a, b) => a - b).join('/');
    const before = new Map(p.bindings_before.map(r => [identity(r), r])),
      after = new Map(p.bindings_after.map(r => [identity(r), r]));
    const changes = [...new Set([...before.keys(), ...after.keys()])].map(k => {
      const a = before.get(k),
        b = after.get(k);
      return {
        k,
        a,
        b,
        state: !a ? 'Added' : !b ? 'Removed' : same(a, b) ? 'Unchanged' : 'Modified'
      };
    });
    const count = changes.filter(r => r.state !== 'Unchanged').length;
    const labels = {
      Added: tx('Added', 'Добавлено'),
      Removed: tx('Removed', 'Удалено'),
      Modified: tx('Modified', 'Изменено'),
      Unchanged: tx('Unchanged', 'Без изменений')
    };
    const rgbFields = [['on', tx('Lighting enabled', 'Подсветка'), v => v ? tx('On', 'Вкл.') : tx('Off', 'Выкл.')], ['effect', tx('Effect', 'Эффект'), v => effects[v] || String(v)], ['brightness', tx('Brightness', 'Яркость'), v => `${v} / 9`], ['speed', tx('Speed', 'Скорость'), v => `${v} / 3`], ['index', tx('Active color', 'Активный цвет'), (v, r) => /*#__PURE__*/React.createElement("span", {
      className: "inline-flex flex-wrap items-center gap-2"
    }, /*#__PURE__*/React.createElement("span", {
      style: {
        background: r.colors[v],
        width: 20,
        height: 20,
        border: '1px solid var(--line)',
        borderRadius: 4
      }
    }), tx('Slot', 'Слот'), " ", v + 1, " \xB7 ", r.colors[v])], ...p.rgb_before.colors.map((_, i) => ['colors', `${tx('Color slot', 'Цветовой слот')} ${i + 1}`, v => /*#__PURE__*/React.createElement("span", {
      className: "inline-flex items-center gap-2"
    }, /*#__PURE__*/React.createElement("span", {
      style: {
        background: v[i],
        width: 20,
        height: 20,
        border: '1px solid var(--line)',
        borderRadius: 4
      }
    }), v[i]), i])];
    const rgbRows = rgbFields.filter(([k, _, f, i]) => all || (i === undefined ? p.rgb_before[k] !== p.rgb_after[k] || k === 'index' && p.rgb_before.colors[p.rgb_before.index] !== p.rgb_after.colors[p.rgb_after.index] : p.rgb_before[k][i] !== p.rgb_after[k][i]));
    const row = (label, a, b) => /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-3 gap-2 border-b border-[var(--line)] py-2 text-sm items-center",
      key: label
    }, /*#__PURE__*/React.createElement("span", {
      className: "opacity-75"
    }, label), /*#__PURE__*/React.createElement("span", {
      className: "break-words min-w-0"
    }, a), /*#__PURE__*/React.createElement("span", {
      className: "break-words min-w-0"
    }, b));
    const header = /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-3 gap-2 text-xs opacity-70"
    }, /*#__PURE__*/React.createElement("span", null, tx('Setting', 'Параметр')), /*#__PURE__*/React.createElement("span", null, tx('Current', 'Сейчас')), /*#__PURE__*/React.createElement("span", null, tx('Target', 'Цель')));
    const binding = r => !r ? /*#__PURE__*/React.createElement("p", {
      className: "text-sm opacity-70"
    }, tx('No binding', 'Нет назначения')) : /*#__PURE__*/React.createElement("div", {
      className: "min-w-0"
    }, /*#__PURE__*/React.createElement("p", {
      className: "font-title text-lg"
    }, {
      dks: 'Dynamic Keystroke (DKS)',
      mt: 'Mod Tap',
      socd: 'Snappy Tappy (SOCD)',
      rs: 'Rappy Snappy',
      toggle: 'Toggle Key'
    }[r.kind]), r.kind === 'dks' ? /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, "Shallow ", (r.depths[0] / 10).toFixed(1), " mm \xB7 Deep ", (r.depths[1] / 10).toFixed(1), " mm"), /*#__PURE__*/React.createElement("div", {
      className: "grid gap-1 mt-2",
      style: {
        gridTemplateColumns: 'minmax(45px,1fr) repeat(4,minmax(27px,1fr))'
      }
    }, /*#__PURE__*/React.createElement("span", null), [1, 2, 3, 4].map(i => /*#__PURE__*/React.createElement("span", {
      key: i,
      className: "text-xs text-center opacity-70"
    }, i)), r.actions.filter(a => a.code && a.spans.length).map((a, i) => /*#__PURE__*/React.createElement(React.Fragment, {
      key: i
    }, /*#__PURE__*/React.createElement("span", {
      className: "text-xs break-words self-center"
    }, output(a.code)), [0, 1, 2, 3].map(j => {
      const span = a.spans.find(([x, y]) => x <= j && j <= y);
      return /*#__PURE__*/React.createElement("span", {
        key: j,
        className: "text-xs text-center rounded p-1",
        style: {
          background: span ? span[0] === span[1] ? '#315b81' : '#326d50' : 'rgba(127,127,127,.12)',
          color: span ? '#fff' : undefined
        }
      }, span ? span[0] === span[1] ? 'Tap' : j === span[0] ? 'Hold' : j === span[1] ? 'End' : '—' : '·');
    }))))) : r.kind === 'mt' ? /*#__PURE__*/React.createElement("div", {
      className: "text-sm mt-1"
    }, "Tap: ", output(r.tap), " \xB7 Hold: ", output(r.hold), " \xB7 ", r.duration, " ms") : r.kind === 'socd' ? /*#__PURE__*/React.createElement("div", {
      className: "text-sm mt-1"
    }, r.pair.map(keyLabel).join(' / '), " \xB7 ", ['Last Input Priority', 'Absolute Priority — Key 1', 'Absolute Priority — Key 2', 'Neutral'][r.priority], " \xB7 ALT ", r.alternative ? 'ON' : 'OFF') : r.kind === 'rs' ? /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, "Depth priority") : /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, tx('Press to toggle', 'Нажатие переключает состояние')));
    // What lives on this PC: null in a profile of 2.9.1 and older.
    const pc = p.pc,
      mm = v => v ? `${v === 35 ? '0.15' : (v / 10).toFixed(1)} mm` : tx('as Press', 'как Press'),
      setOf = r => JSON.stringify(canonical(r));
    const offRows = pc ? [...pc.off_after.filter(r => !pc.off_before.some(x => same(x, r))).map(r => [r, labels.Added]), ...pc.off_before.filter(r => !pc.off_after.some(x => same(x, r))).map(r => [r, labels.Removed])] : [];
    const lightNames = {
      scenes: tx('effects', 'эффекты'),
      enabled: tx('on or off', 'включён или выключен'),
      level: tx('brightness', 'яркость'),
      sleep: tx('turning off when idle', 'гашение при бездействии'),
      speed: tx('speed', 'скорость'),
      pace: tx('speed of stock effects', 'скорость штатных эффектов'),
      paint: tx('own colours', 'свои цвета'),
      tune: tx('settings of effects', 'настройки эффектов'),
      mask: tx('painted by hand', 'раскраска вручную'),
      gains: tx('brightness of effects', 'яркость эффектов'),
      areas: tx('screen areas', 'области экрана'),
      orbits: tx('keys of “Orbit”', 'клавиши «Орбиты»'),
      based: tx('colours from the base', 'цвета от основы'),
      donors: tx('which base', 'от какой основы'),
      caps: 'Caps Lock'
    };
    const pointCount = pc ? new Set([...pc.points.map(x => x.index), ...pc.continuous]).size + (pc.fine ? 1 : 0) : 0;
    const more = !pc ? /*#__PURE__*/React.createElement("p", {
      className: "text-sm rounded-lg border border-[var(--line)] p-3",
      "data-testid": "profile-old"
    }, tx('This profile was saved by an older version of Aether. First press points, Continuous Rapid Trigger, Fine tuning, macros, the light of Aether and assignments that are off stay as they are now. To have them in the profile, apply it, set what you need and press “Save again” on its card.', 'Этот профиль сохранён старой версией Aether. Пороги первого нажатия, Continuous Rapid Trigger, тонкая настройка, макросы, свет Aether и выключенные назначения останутся как сейчас. Чтобы они вошли в профиль, примените его, настройте нужное и нажмите «Сохранить заново» на его карточке.')) : /*#__PURE__*/React.createElement("div", {
      "data-testid": "profile-pc",
      className: "space-y-4"
    }, pointCount > 0 && /*#__PURE__*/React.createElement("section", null, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg mb-2"
    }, tx('First press point, Continuous RT, Fine tuning', 'Порог первого нажатия, Continuous RT, тонкая настройка')), pc.points.length > 0 && /*#__PURE__*/React.createElement(React.Fragment, null, header, pc.points.map(x => row(keyLabel(x.index), mm(x.before), mm(x.after)))), pc.continuous.length > 0 && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2"
    }, tx('Continuous Rapid Trigger changes for: ', 'Continuous Rapid Trigger изменится у клавиш: '), pc.continuous.map(keyLabel).join(', ')), pc.fine && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2"
    }, tx('Adaptive Rapid Trigger or the dead zone at the bottom changes.', 'Изменятся Adaptive Rapid Trigger или мёртвая зона у дна.'))), pc.replace_saved && /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('Applying this profile also replaces the saved first press settings, even when automatic restore is off. Cancel to keep them.', 'Применение профиля заменит сохранённые пороги даже при выключенном автовосстановлении. Чтобы оставить их, отмените применение.')), pc.no_points && /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-amber-400"
    }, tx('Partial comparison. First press points are unavailable and will be skipped.', 'Сравнение неполное. Пороги первого нажатия недоступны и будут пропущены.')), offRows.length > 0 && /*#__PURE__*/React.createElement("section", null, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg mb-2"
    }, tx('Advanced Keys that are off', 'Выключенные расширенные клавиши')), offRows.map(([r, state], i) => /*#__PURE__*/React.createElement("div", {
      key: i + setOf(r),
      className: "border border-[var(--line)] rounded-xl p-3 mb-2"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex justify-between gap-2 mb-1"
    }, /*#__PURE__*/React.createElement("span", {
      className: "font-title text-xl"
    }, r.pair?.map(keyLabel).join(' / ') || keyLabel(r.target)), /*#__PURE__*/React.createElement("span", {
      className: "text-sm"
    }, state)), binding(r)))), pc.layers?.length > 0 && /*#__PURE__*/React.createElement("section", {
      "data-testid": "profile-layers"
    }, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg mb-2"
    }, tx('Keys with Fn', 'Клавиши с Fn')), header, pc.layers.map(x => row(['Fn', 'Fn + Shift', 'Fn + Shift + Alt'][x.layer - 1] + ' + ' + keyLabel(x.index), tx(...x.before), tx(...x.after)))), pc.macros.length > 0 && /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('Macros that come back: ', 'Вернутся макросы: '), pc.macros.join(', ')), pc.light.length > 0 && /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('The light of Aether changes: ', 'В свете Aether изменится: '), pc.light.map(k => lightNames[k] || k).join(', '), "."));
    return /*#__PURE__*/React.createElement("div", {
      className: "mt-3 space-y-4",
      "data-testid": "profile-visual-diff"
    }, /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-2 gap-2"
    }, /*#__PURE__*/React.createElement("div", {
      className: "border border-[var(--line)] rounded-lg p-3"
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-70"
    }, tx('Current configuration', 'Текущая конфигурация')), /*#__PURE__*/React.createElement("b", null, tx('Keyboard', 'Клавиатура'))), /*#__PURE__*/React.createElement("div", {
      className: "border border-[var(--line)] rounded-lg p-3"
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-70"
    }, tx('Target profile', 'Целевой профиль')), /*#__PURE__*/React.createElement("b", {
      className: "break-words"
    }, p.name))), /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-2 gap-2"
    }, [[tx('Actuation / Rapid Trigger', 'Срабатывание / Rapid Trigger'), p.trigger_changes.length], [tx('Key Remapping', 'Переназначение'), p.map_changes.length], [tx('RGB Lighting', 'Подсветка'), p.rgb_changed ? 1 : 0], [tx('Advanced Keys', 'Расширенные клавиши'), count + offRows.length], ...(pc ? [[tx('First press and Fine tuning', 'Первое нажатие и тонкая настройка'), pointCount], [tx('Light of Aether', 'Свет Aether'), pc.light.length], ...(pc.layers?.length ? [[tx('Keys with Fn', 'Клавиши с Fn'), pc.layers.length]] : [])] : [])].map(([n, c]) => /*#__PURE__*/React.createElement("div", {
      key: n,
      className: "border border-[var(--line)] rounded-lg p-3"
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75"
    }, n), /*#__PURE__*/React.createElement("b", null, c ? `${c} ${tx('changed', 'изменено')}` : labels.Unchanged)))), /*#__PURE__*/React.createElement("label", {
      className: "flex gap-2 text-sm"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: all,
      onChange: e => setAll(e.target.checked)
    }), tx('Show unchanged RGB and bindings', 'Показать неизменённые RGB и назначения')), more, (all || p.rgb_changed) && /*#__PURE__*/React.createElement("section", null, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg mb-2"
    }, "RGB Lighting"), header, rgbRows.map(([k, l, f]) => row(l, f(p.rgb_before[k], p.rgb_before), f(p.rgb_after[k], p.rgb_after)))), p.trigger_changes.length > 0 && /*#__PURE__*/React.createElement("section", null, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg mb-2"
    }, "Actuation / Rapid Trigger"), header, p.trigger_changes.map(c => row(keyLabel(c.index), (c.before_mode === 1 ? 'RT Off · ' : c.before_mode === 2 ? 'RT On · ' : '') + c.before.map(v => v.toFixed(1)).join(' / ') + ' mm', (c.after_mode === 1 ? 'RT Off · ' : c.after_mode === 2 ? 'RT On · ' : '') + c.after.map(v => v.toFixed(1)).join(' / ') + ' mm'))), p.map_changes.length > 0 && /*#__PURE__*/React.createElement("section", null, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg mb-2"
    }, "Key Remapping"), header, p.map_changes.map(c => row(keyLabel(c.index), output(c.before), output(c.after)))), (all || count > 0) && /*#__PURE__*/React.createElement("section", null, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg mb-2"
    }, "Advanced Keys"), /*#__PURE__*/React.createElement("div", {
      className: "grid gap-2"
    }, changes.filter(x => all || x.state !== 'Unchanged').map(({
      k,
      a,
      b,
      state
    }) => /*#__PURE__*/React.createElement("div", {
      key: k,
      className: "border border-[var(--line)] rounded-xl p-3"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex items-center justify-between gap-2 mb-3"
    }, /*#__PURE__*/React.createElement("span", {
      className: "font-title text-xl"
    }, (a || b).pair?.map(keyLabel).join(' / ') || keyLabel((a || b).target)), /*#__PURE__*/React.createElement("span", {
      className: "text-sm",
      style: {
        color: state === 'Removed' ? '#e89c94' : state === 'Added' ? '#85c9a6' : state === 'Modified' ? '#e9b353' : undefined
      }
    }, labels[state])), /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-1 md:grid-cols-2 gap-3"
    }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-70 mb-1"
    }, tx('Current', 'Сейчас')), binding(a)), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-70 mb-1"
    }, tx('Target', 'Цель')), binding(b))))), !changes.length && /*#__PURE__*/React.createElement("p", {
      className: "text-sm opacity-70"
    }, tx('No bindings', 'Нет назначений')))), /*#__PURE__*/React.createElement("details", {
      className: "text-xs opacity-75"
    }, /*#__PURE__*/React.createElement("summary", {
      className: "cursor-pointer"
    }, tx('Technical details', 'Технические сведения')), /*#__PURE__*/React.createElement("p", {
      className: "mt-2"
    }, tx('Quarantined slots', 'Изолированные слоты'), ": ", p.quarantined.length ? p.quarantined.join(', ') : tx('None', 'Нет')), /*#__PURE__*/React.createElement("pre", {
      className: "whitespace-pre-wrap break-all mt-2"
    }, JSON.stringify(Object.fromEntries(Object.entries(p).filter(([k]) => !['token', 'key_labels'].includes(k))), null, 2))));
  }

  // Firmware R134 and newer after a pause: about 0.2 mm instead of 0.1 or 0.15. The program knows it from the time of the last key, the keyboard is not asked.
  function Boog75Careful({
    lang
  }) {
    const tx = (en, ru) => lang === 'ru' ? ru : en;
    const [careful, setCareful] = useState(null);
    useEffect(() => {
      if (typeof window.pywebview?.api?.first_press !== 'function') return;
      let alive = true,
        timer = 0;
      const poll = async () => {
        if (!document.hidden) try {
          const r = await window.pywebview.api.first_press();
          if (alive) setCareful(r?.ok ? r.careful ?? null : null);
        } catch {
          if (alive) setCareful(null);
        }
        if (alive) timer = setTimeout(poll, 500);
      };
      poll();
      return () => {
        alive = false;
        clearTimeout(timer);
      };
    }, []);
    return /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3",
      "data-testid": "careful",
      "data-now": careful === null ? '' : careful ? '1' : '0'
    }, careful !== null && /*#__PURE__*/React.createElement("b", null, careful ? tx('Now the first press needs about 0.2 mm. ', 'Сейчас для первого нажатия нужно около 0.2 мм. ') : tx('Now the first press acts as set. ', 'Сейчас первое нажатие срабатывает как задано. ')), /*#__PURE__*/React.createElement("span", {
      className: "text-[var(--text-dim)]"
    }, tx('With firmware R134 or newer the points 0.1 and 0.15 mm become about 0.2 mm after about 14 seconds without keys, so that a shift of the sensors does not press a key. About 4 seconds after the first key they act as set again.', 'С прошивкой R134 и новее примерно через 14 секунд без нажатий пороги 0.1 и 0.15 мм становятся около 0.2 мм, чтобы сдвиг датчиков не нажимал клавиши. Примерно через 4 секунды после первой клавиши снова действует заданный порог.')));
  }

  // Own depth of the first press (firmware R125, for 0.1 mm R126). Values are tenths of a millimetre, 0 is none.
  // First press has one extra value between the first two tenths. Press/Release do not.
  const firstPressText = code => code === 35 ? '0.15' : (code / 10).toFixed(1);
  const firstPressCode = (text, wide) => {
    const value = text.replace(',', '.');
    if (value === '0.15') return wide ? 35 : null;
    if (!/^(?:[0-3]\.[0-9]|[1-3])$/.test(value)) return null;
    const code = Math.round(Number(value) * 10);
    return code >= 1 && code <= 34 ? code : null;
  };
  function Boog75Points({
    lang,
    points,
    selected,
    layout,
    busy,
    connected,
    writeLock,
    call,
    setPoints,
    setStatus,
    buttonClass,
    cardClass,
    wary
  }) {
    const tx = (en, ru) => lang === 'ru' ? ru : en;
    const [value, setValue] = useState('1.5');
    const ready = points?.state === 'ready';
    const name = i => {
      const k = layout.find(k => Number(k.index) === i);
      return k ? window.AetherBoog75Key.name(k) : `#${i}`;
    };
    const order = layout.map(k => Number(k.index));
    const chosen = order.filter(i => selected.has(i)),
      fit = chosen.filter(i => points?.eligible.includes(i)),
      unfit = chosen.filter(i => !points?.eligible.includes(i));
    const own = ready ? chosen.filter(i => points.values[i]) : [];
    const text = window.AetherBoog75Point;
    const wide = points?.fine?.state === 'ready',
      code = firstPressCode(value, wide);
    const ticks = Array.from({
      length: 34
    }, (_, i) => i + 1);
    if (wide) ticks.splice(1, 0, 35);
    const groups = {};
    if (ready) for (const i of order) {
      const v = points.values[i];
      if (v) (groups[v] ??= []).push(name(i));
    }
    // Take over the present point when the selection has a single one.
    const same = own.length && own.length === chosen.length && new Set(own.map(i => points.values[i])).size === 1 ? points.values[own[0]] : 0;
    useEffect(() => {
      if (same) setValue(firstPressText(same));
    }, [same, selected]);
    const setAuto = async on => {
      const r = await window.pywebview.api.points_auto(on);
      if (r?.ok) setPoints(p => p && {
        ...p,
        auto: r.auto
      });else setStatus(r?.error || 'Unknown error');
    };
    return /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "data-testid": "points-panel"
    }, points?.restore_pending && /*#__PURE__*/React.createElement("p", {
      role: "status"
    }, tx('Restore pending. Saving now copies the current keyboard values.', 'Ожидается восстановление. При сохранении в профиль попадут текущие значения клавиатуры.')), /*#__PURE__*/React.createElement("h2", {
      className: "flex items-center gap-2"
    }, tx('First press point', 'Порог первого нажатия'), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('About the first press point', 'О пороге первого нажатия'),
      text: tx('How deep a fully released key must go to act. After that Rapid Trigger works with its own distances.\n\nWith firmware R126 and newer the point also works after an incomplete release: a key that rose above its point acts at the point again, even if the Press distance is larger. 0.1 mm needs R126 or newer too; the slightest touch or sensor noise can then press the key.\n\nThe keyboard keeps points only while it has power. A full profile contains them.', 'На какой глубине срабатывает клавиша, если до этого она была полностью отпущена. Дальше работает Rapid Trigger со своими расстояниями.\n\nС прошивкой R126 и новее порог действует и после неполного отпускания: клавиша, поднявшаяся выше порога, снова сработает на нём, даже если расстояние Press больше. 0,1 мм тоже требует R126 или новее; тогда клавишу может нажать лёгкое касание или шум датчика.\n\nКлавиатура помнит пороги, только пока есть питание. Полный профиль их содержит.')
    })), /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)] mt-1"
    }, tx('For keys with Rapid Trigger: how deep the first press acts.', 'Для клавиш с Rapid Trigger: на какой глубине срабатывает первое нажатие.')), !ready && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3",
      "data-testid": "points-state"
    }, !connected || !points ? tx('Read the keyboard first.', 'Сначала прочитайте клавиатуру.') : tx('This firmware has no own points. Firmware R125 or newer is needed.', 'Эта прошивка своего порога не умеет. Нужна прошивка R125 или новее.')), ready && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "flex gap-3 mt-4 items-center"
    }, /*#__PURE__*/React.createElement("input", {
      "aria-label": tx('First press point', 'Порог первого нажатия'),
      "aria-valuetext": value + ' ' + tx('mm', 'мм'),
      className: "flex-1 min-w-0",
      type: "range",
      min: "0",
      max: ticks.length - 1,
      step: "1",
      value: ticks.indexOf(code || same || 15),
      disabled: busy,
      onChange: e => setValue(firstPressText(ticks[Number(e.target.value)]))
    }), /*#__PURE__*/React.createElement("input", {
      "aria-label": tx('First press point value', 'Порог первого нажатия — значение'),
      className: "a2-num font-mono",
      type: "text",
      inputMode: "decimal",
      "aria-invalid": code === null,
      value: value,
      disabled: busy,
      onChange: e => setValue(e.target.value.replace(',', '.'))
    }), " ", tx('mm', 'мм')), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: busy || !!writeLock || !fit.length || code === null || points.damaged,
      onClick: () => call('points_set', fit, code)
    }, tx('Set for selected', 'Задать выбранным'), " \xB7 ", fit.length), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !!writeLock || !own.length || points.damaged,
      onClick: () => call('points_set', own, 0)
    }, tx('Remove from selected', 'Убрать у выбранных'), " \xB7 ", own.length)), unfit.length > 0 && /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-amber-400 mt-2",
      "data-testid": "points-unfit"
    }, tx('Skipped: ', 'Будут пропущены: '), unfit.map(name).join(', '), ". ", tx('Fn, keys with RT Off, and keys with DKS or another advanced assignment have no own point.', 'Своего порога нет у Fn, у клавиш с выключенным RT и у клавиш с DKS или другим расширенным назначением.')), /*#__PURE__*/React.createElement("div", {
      className: "text-sm mt-3",
      "data-testid": "points-list"
    }, Object.keys(groups).length ? Object.entries(groups).sort((a, b) => text(Number(a[0])) - text(Number(b[0]))).map(([v, names]) => /*#__PURE__*/React.createElement("p", {
      key: v
    }, /*#__PURE__*/React.createElement("b", {
      className: "font-mono"
    }, boog75Num(lang, text(Number(v))), " ", tx('mm', 'мм')), ": ", names.length === 80 ? tx('all keys except Fn', 'все клавиши, кроме Fn') : names.join(', '))) : /*#__PURE__*/React.createElement("p", {
      className: "text-[var(--text-dim)]"
    }, tx('No own points: the first press follows the Press distance.', 'Своих порогов нет: первое нажатие идёт по расстоянию Press.'))), wary && /*#__PURE__*/React.createElement(Boog75Careful, {
      lang: lang
    }), /*#__PURE__*/React.createElement("label", {
      className: "flex gap-2 items-center mt-3 text-sm"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: points.auto,
      disabled: busy || points.damaged,
      onChange: e => setAuto(e.target.checked)
    }), tx('Send again when the keyboard is switched on (while the program runs)', 'Отправлять снова после включения клавиатуры (пока программа запущена)'))));
  }

  // Sections, groups and screens of the window. The names are [English, Russian].
  const BOOG75_SECTIONS = [{
    id: 'keyboard',
    name: ['Keyboard', 'Клавиатура'],
    groups: [{
      name: ['Profiles', 'Профили'],
      items: [['quick', ['Quick settings', 'Быстрые настройки']], ['profiles', ['My profiles', 'Мои профили']]]
    }, {
      name: ['Keyboard configuration', 'Настройка клавиатуры'],
      items: [['actuation', ['Actuation point', 'Точка срабатывания']], ['rt', ['Rapid Trigger', 'Rapid Trigger']], ['fine', ['Fine tuning', 'Тонкая настройка']], ['lighting', ['Lighting', 'Подсветка']], ['remap', ['Remap', 'Переназначение']], ['macros', ['Macros', 'Макросы']], ['advanced', ['Advanced Keys', 'Расширенные клавиши']]]
    }]
  }, {
    id: 'check',
    name: ['Checks', 'Проверка'],
    groups: [{
      name: ['See how it works', 'Посмотреть в работе'],
      items: [['test', ['Key test', 'Проверка клавиш']], ['depth', ['Key depth', 'Глубина']]]
    }, {
      name: ['Firmware', 'Прошивка'],
      items: [['firmware', ['Firmware update', 'Подготовка к прошивке']]]
    }, {
      name: ['For repairs', 'Для разбора'],
      items: [['diagnostics', ['Diagnostics', 'Диагностика']]]
    }]
  }, {
    id: 'settings',
    name: ['Settings', 'Настройки'],
    groups: [{
      name: ['Aether', 'Aether'],
      items: [['interface', ['Interface', 'Интерфейс']], ['connection', ['Connection', 'Подключение и фон']], ['calibration', ['Calibration', 'Калибровка']], ['about', ['About', 'О программе']]]
    }]
  }];
  const BOOG75_ICONS = {
    keyboard: 'M3 6h18v12H3zM7 10h.01M11 10h.01M15 10h.01M8 14h8',
    check: 'M4 13l5 5L20 6',
    settings: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4',
    fold: 'M14 6l-6 6 6 6M19 6v12',
    unfold: 'M10 6l6 6-6 6M5 6v12',
    quick: 'M13 3L5 14h6l-1 7 8-11h-6z',
    profiles: 'M4 5h7v6H4zM13 5h7v6h-7zM4 13h7v6H4zM16.5 13v6M13.5 16h6',
    actuation: 'M5 4h14M5 20h14M12 7v10M9 10l3-3 3 3M9 14l3 3 3-3',
    rt: 'M8 4v14M5 15l3 3 3-3M16 20V6M13 9l3-3 3 3',
    lighting: 'M4 18h16M12 14V6M6 14L4 9M18 14l2-5M9 14L8 8M15 14l1-6',
    remap: 'M5 8h11l-3-3M19 16H8l3 3',
    macros: 'M5 6h9M5 12h6M5 18h4M15 11v8l6-4z',
    advanced: 'M5 5h14v14H5zM9 14l3-4 3 4',
    fine: 'M4 8h16M4 16h16M9 5v6M15 13v6',
    depth: 'M4 5h16M7 5v8M12 5v14M17 5v5',
    test: 'M4 7h16v10H4zM8 12l2 2 5-4',
    calibration: 'M3 6h18M3 12h18M3 18h18M8 3v6M16 9v6M10 15v6',
    diagnostics: 'M3 12h4l3-7 4 14 3-7h4',
    firmware: 'M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4',
    interface: 'M4 5h16v11H4zM9 20h6M12 16v4',
    connection: 'M9 3v6M15 3v6M6 9h12v3a6 6 0 01-12 0zM12 18v3',
    about: 'M12 4a8 8 0 100 16 8 8 0 000-16zM12 11v5M12 8h.01'
  };
  const Boog75Icon = ({
    name
  }) => /*#__PURE__*/React.createElement("svg", {
    width: "20",
    height: "20",
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: "1.8",
    strokeLinecap: "round",
    strokeLinejoin: "round",
    "aria-hidden": "true"
  }, /*#__PURE__*/React.createElement("path", {
    d: BOOG75_ICONS[name]
  }));

  // Depth of the selected keys next to their settings. Asks only after a click, with the call and the pace of the “Key depth” screen.
  function Boog75Live({
    lang,
    busy,
    depthPaused,
    buttonClass,
    cardClass,
    layout,
    chosen,
    mark
  }) {
    const tx = (en, ru) => lang === 'ru' ? ru : en;
    const [on, setOn] = useState(false),
      [depths, setDepths] = useState(null),
      [acts, setActs] = useState(null),
      [error, setError] = useState('');
    const able = typeof window.pywebview?.api?.key_depth === 'function',
      paused = useRef(busy);
    paused.current = busy;
    useEffect(() => {
      if (depthPaused) {
        setError('');
        return;
      }
      if (!on) return;
      let alive = true,
        timer = 0;
      const poll = async () => {
        let wait = 75;
        if (document.hidden || paused.current) wait = 500;else {
          let r;
          try {
            r = await window.pywebview.api.key_depth();
          } catch {
            r = null;
          }
          if (!alive) return;
          if (r?.ok) {
            setDepths(r.depths);
            setActs(r);
            setError('');
          } else {
            setDepths(null);
            setActs(null);
            setError(tx('No current depth reading. Trying again…', 'Нет свежего замера глубины. Пробую ещё раз…'));
            wait = 1000;
          }
        }
        if (alive) timer = setTimeout(poll, wait);
      };
      poll();
      return () => {
        alive = false;
        clearTimeout(timer);
        setDepths(null);
        setActs(null);
        setError('');
      };
    }, [on, depthPaused]);
    if (depthPaused) return /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "data-testid": "live-card"
    }, /*#__PURE__*/React.createElement("h2", null, tx('Live depth', 'Глубина вживую')), /*#__PURE__*/React.createElement("p", null, tx('Connect to resume depth readings.', 'Подключите клавиатуру, чтобы возобновить чтение глубины.')));
    const name = i => {
      const k = layout.find(k => Number(k.index) === i);
      return k ? window.AetherBoog75Key.name(k) : '#' + i;
    };
    return /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "data-testid": "live-card"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex items-center justify-between gap-3"
    }, /*#__PURE__*/React.createElement("h2", null, tx('Live depth', 'Глубина вживую')), /*#__PURE__*/React.createElement(window.AetherBoog75Switch, {
      label: tx('Live depth', 'Глубина вживую'),
      checked: on,
      disabled: !able || !on && !chosen.length,
      onChange: setOn
    })), /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)] mt-1"
    }, tx('Shows how deep up to four selected keys are pressed. The line is the first press point. Green: the key has acted.', 'Показывает, как глубоко нажаты выбранные клавиши, до четырёх сразу. Черта: точка первого нажатия. Зелёный: клавиша сработала.')), error && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "text-sm text-amber-400 mt-2"
    }, error), on && /*#__PURE__*/React.createElement("div", {
      className: "flex gap-5 mt-3"
    }, chosen.map(i => {
      const v = depths?.[i] ?? 0,
        m = mark(i),
        lit = !!acts?.on?.includes(i);
      return /*#__PURE__*/React.createElement("div", {
        key: i,
        className: "text-center"
      }, /*#__PURE__*/React.createElement("div", {
        className: "relative rounded-md overflow-hidden mx-auto bg-[#15181a]",
        style: {
          width: 36,
          height: 120
        }
      }, /*#__PURE__*/React.createElement("div", {
        "data-testid": 'live-bar-' + i,
        "data-on": lit ? '1' : '0',
        style: {
          height: `${v / 40 * 100}%`,
          background: lit ? window.AetherBoog75On : 'var(--accent)'
        }
      }), m != null && /*#__PURE__*/React.createElement("div", {
        style: {
          position: 'absolute',
          left: 0,
          right: 0,
          top: `${m / 4 * 100}%`,
          borderTop: '2px solid #fff'
        }
      })), /*#__PURE__*/React.createElement("b", {
        className: "block mt-1"
      }, name(i)), /*#__PURE__*/React.createElement("span", {
        className: "font-mono text-sm",
        "data-testid": 'live-' + i
      }, depths ? (v / 10).toFixed(1) : '—'));
    }), !chosen.length && /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('Choose keys above.', 'Выберите клавиши выше.'))), on && acts?.keys && /*#__PURE__*/React.createElement(window.AetherBoog75LastPress, {
      last: acts.last,
      mark: mark,
      name: name,
      lang: lang
    }));
  }
  function Boog75Preview() {
    const [lang, setLang] = useState(() => boog75Pref('boog75-language', ['en', 'ru'], 'en'));
    const [scale, setScale] = useState(() => boog75Pref('boog75-scale', ['85', '100', '115'], '100'));
    const t = s => boog75Translate(lang, s);
    useEffect(() => {
      try {
        localStorage.setItem('boog75-language', lang);
        localStorage.setItem('boog75-scale', scale);
      } catch {}
      document.documentElement.lang = lang;
    }, [lang, scale]);
    const [theme, setTheme] = useTheme();
    const [layout, setLayout] = useState([]),
      [keys, setKeys] = useState([]);
    const [selected, setSelected] = useState(new Set());
    const [make, setMake] = useState('1.0'),
      [release, setRelease] = useState('0.3');
    const [stagedPreset, setStagedPreset] = useState(null);
    const [points, setPoints] = useState(null);
    const [table, setTable] = useState(null); // Press/Release in the keyboard against what was set, see boog75_distances.py
    const takeTable = next => setTable(old => JSON.stringify(old) === JSON.stringify(next) ? old : next);
    const [update, setUpdate] = useState(null),
      [firmware, setFirmware] = useState(null),
      [compareNow, setCompareNow] = useState(false); // boog75_update.py and boog75_firmware.py
    const same = next => old => JSON.stringify(old) === JSON.stringify(next) ? old : next;
    const asked = useRef(false); // a window that has not asked the program for anything yet stays silent
    const [pointsDamaged, setPointsDamaged] = useState(false),
      [recoverPoints, setRecoverPoints] = useState(false);
    const [pointsUnsaved, setPointsUnsaved] = useState(false),
      [pointsIncomplete, setPointsIncomplete] = useState(false);
    const takeSafety = s => {
      asked.current = true;
      takeTable(s?.table || null);
      setUpdate(same(s?.update || null));
      setFirmware(same(s?.firmware || null));
      setPointsDamaged(!!s?.points_damaged);
      const fresh = s?.points_refresh;
      setPointsUnsaved(!!s?.points_unsaved);
      setPointsIncomplete(!!s?.points_incomplete);
      if (fresh) setPoints(old => old && fresh.revision > old.revision ? {
        ...old,
        ...fresh
      } : old);
    };
    const [triggerMode, setTriggerMode] = useState(null),
      [modeConsent, setModeConsent] = useState(false);
    // Editor-only memory, scoped to the exact selection and mode; never auto-written.
    const modeDrafts = useRef(new Map());
    const [writeMake, setWriteMake] = useState(true),
      [writeRelease, setWriteRelease] = useState(true);
    const [busy, setBusy] = useState(false),
      [connected, setConnected] = useState(false);
    const [status, setStatus] = useState('Connect your BOOG75 and click Read keyboard.');
    const [confirm, setConfirm] = useState(false);
    const [applyError, setApplyError] = useState(null);
    const [themeOpen, setThemeOpen] = useState(false);
    const [tab, setTab] = useState('quick'),
      [menu, setMenu] = useState(false),
      [folded, setFolded] = useState(() => {
        try {
          return localStorage.getItem('boog75-sidebar') === 'folded';
        } catch {
          return false;
        }
      }),
      [activeProfile, setActiveProfile] = useState(null),
      [split, setSplit] = useState(true),
      [testPage, setTestPage] = useState('all'),
      [profiles, setProfiles] = useState([]),
      [profileName, setProfileName] = useState(''),
      [profileAction, setProfileAction] = useState(null);
    const [rgb, setRgb] = useState(null),
      [rgbConfirm, setRgbConfirm] = useState(false);
    const [lightingPage, setLightingPage] = useState('effects');
    const page = useRef(null);
    useEffect(() => {
      page.current?.scrollTo(0, 0);
    }, [tab, lightingPage, testPage]);
    const rgbValid = (() => {
      try {
        boog75HardwareRgb(rgb);
        return true;
      } catch {
        return false;
      }
    })();
    const [profileDetails, setProfileDetails] = useState([]);
    const [profileMatch, setProfileMatch] = useState(null);
    const [fullPreview, setFullPreview] = useState(null),
      [profileRecovery, setProfileRecovery] = useState(null),
      [localManage, setLocalManage] = useState(null),
      [newProfileName, setNewProfileName] = useState('');
    const [profileText, setProfileText] = useState(''),
      [diagnosticText, setDiagnosticText] = useState('');
    const [usbText, setUsbText] = useState(''),
      [usbPath, setUsbPath] = useState('');
    const [version, setVersion] = useState(null),
      [keymap, setKeymap] = useState([]);
    const [remapOptions, setRemapOptions] = useState([]),
      [remapIndices, setRemapIndices] = useState([]);
    const [remapTaken, setRemapTaken] = useState({}),
      [remapUndo, setRemapUndo] = useState(false),
      [remapStart, setRemapStart] = useState(null); // start: a macro that waits for its key
    const [layers, setLayers] = useState(null); // the keys with Fn, from the memory of Aether
    const takeKeymap = r => {
      setKeymap(r.keymap);
      setRemapIndices(r.remap_indices || []);
      setRemapOptions(r.remap_options || []);
      setRemapTaken(r.remap_taken || {});
      setRemapUndo(!!r.remap_undo);
    };
    const [autoConnect, setAutoConnect] = useState(() => {
      try {
        return localStorage.getItem('boog75-autoconnect') !== 'off';
      } catch {
        return true;
      }
    });
    const [socd, setSocd] = useState(null),
      [socdPriority, setSocdPriority] = useState(0),
      [socdAlt, setSocdAlt] = useState(true),
      [socdReview, setSocdReview] = useState(null),
      [socdConsent, setSocdConsent] = useState(false);
    const [bindingIndices, setBindingIndices] = useState([]),
      [pair, setPair] = useState([46, 48]),
      [pick, setPick] = useState(0),
      [bindingMode, setBindingMode] = useState('socd');
    const [dks, setDks] = useState(null),
      [dksTargets, setDksTargets] = useState([]),
      [dksOutputs, setDksOutputs] = useState([]);
    const [mt, setMt] = useState(null),
      [toggleStatus, setToggle] = useState(null);
    const [managedAvailable, setManagedAvailable] = useState(false),
      [managed, setManaged] = useState(null);
    const extraActive = r => !!r && ['pending', 'acknowledged', 'clearing'].includes(r.state);
    const extraLocked = extraActive(mt) || extraActive(toggleStatus);
    const dksLocked = !!dks && ['pending', 'acknowledged', 'clearing'].includes(dks.state);
    const priorities = ['Last Input Priority', 'Absolute Priority — Key 1', 'Absolute Priority — Key 2', 'Neutral'];
    const keyLabel = i => layout.find(k => Number(k.index) === i)?.name || ({
      '46': 'A',
      '48': 'D'
    }[i] ?? `#${i}`);
    const pairLabel = ps => ps.map(keyLabel).join(' / ');
    const localPair = socd?.pair || [46, 48];
    const locked = !!socd && ['pending', 'acknowledged', 'clearing'].includes(socd.state);
    const draftDisabled = busy || !connected || !socd || locked || dksLocked || extraLocked || !!socdReview;
    const selectPairKey = i => {
      if (draftDisabled || !bindingIndices.includes(i)) return;
      if (pair[1 - pick] === i) {
        setPick(1 - pick);
        return;
      }
      setPair(old => old.map((k, n) => n === pick ? i : k));
      setPick(1 - pick);
    };
    const [writeLock, setWriteLock] = useState(null);
    const [presetFirst, setPresetFirst] = useState(true);
    const writesHardware = new Set(['apply', 'apply_rgb', 'load_profile', 'apply_full_profile', 'recover_full_profile', 'remap_keys', 'undo_remap', 'socd_apply', 'socd_clear', 'dks_apply', 'dks_clear', 'mt_apply', 'toggle_apply', 'extra_clear', 'bindings_apply', 'bindings_remove', 'bindings_switch', 'bindings_recover', 'points_set', 'fine_set', 'crt_set', 'distances_restore', 'layers_write', 'layers_undo', 'layers_back']);
    const running = useRef(false);
    const autoCancelled = useRef(false);
    const [depthPaused, setDepthPaused] = useState(false);
    const effects = ['Spectrum cycle', 'Static', 'Left-right wave', 'Breathing', 'Snake', 'Magnetic radiation', 'Rotation'];
    const patchRgb = (k, v) => {
      setRgb(old => ({
        ...old,
        [k]: v
      }));
      setRgbConfirm(false);
    };
    const map = Object.fromEntries(keys.map(k => [k.index, k]));
    const valid = v => /^(?:[0-3]\.[0-9]|4\.0|[1-4])$/.test(v) && Number(v) >= 0.1 && Number(v) <= 4;
    const editable = selected.size > 0 && [...selected].every(i => [1, 2].includes(map[i]?.mode));
    const actualModes = [...new Set([...selected].map(i => map[i]?.mode))];
    const targetModes = triggerMode === null ? actualModes : [triggerMode];
    const fixed = targetModes.length === 1 && targetModes[0] === 1;
    const modeDraftKey = (indices, mode) => `${[...indices].sort((a, b) => a - b).join(',')}|${mode}`;
    const commonPair = (indices, table, mode) => {
      const rows = [...indices].map(i => table[i]);
      if (!rows.length || rows.some(k => !k || k.mode !== mode || !Number.isFinite(k.make) || !Number.isFinite(k.break))) return null;
      const k = rows[0];
      return rows.every(r => r.make === k.make && r.break === k.break) ? [k.make.toFixed(1), k.break.toFixed(1)] : null;
    };
    const rememberModeDraft = () => {
      const m = triggerMode ?? (actualModes.length === 1 ? actualModes[0] : null);
      if (![1, 2].includes(m) || !valid(make) || !valid(release) || m === 1 && (Number(make) < .2 || Number(make) > 3.4 || Number(release) >= Number(make))) return;
      // Do not pretend that a mixed or partially staged hardware selection has a single pair.
      if (triggerMode === null && (!writeMake || !writeRelease)) {
        const pair = commonPair(selected, map, m);
        if (!pair) return;
        modeDrafts.current.set(modeDraftKey(selected, m), [writeMake ? make : pair[0], writeRelease ? release : pair[1]]);
      } else modeDrafts.current.set(modeDraftKey(selected, m), [make, release]);
    };
    const chooseTriggerMode = m => {
      if (triggerMode === m) return;
      rememberModeDraft();
      setTriggerMode(m);
      setStagedPreset(null);
      const target = m ?? (actualModes.length === 1 ? actualModes[0] : null);
      if (![1, 2].includes(target)) return;
      const pair = modeDrafts.current.get(modeDraftKey(selected, target)) || commonPair(selected, map, target) || (m === null ? null : target === 1 ? ['2.0', '1.0'] : ['1.0', '0.3']);
      if (pair) {
        setMake(pair[0]);
        setRelease(pair[1]);
      }
      if (m !== null) {
        setWriteMake(true);
        setWriteRelease(true);
      }
      if (pair && pair[0] !== pair[1]) setSplit(true);
    };
    const refreshModeDraft = (rows, clear = false) => {
      if (clear) modeDrafts.current.clear();
      if (!rows) return;
      const table = Object.fromEntries(rows.map(k => [k.index, k]));
      const modes = [...new Set([...selected].map(i => table[i]?.mode))];
      // Readback replaces the active mode draft; the inactive mode is PC-only memory.
      for (const m of modes) {
        if ([1, 2].includes(m)) modeDrafts.current.delete(modeDraftKey(selected, m));
      }
      if (modes.length === 1 && [1, 2].includes(modes[0])) {
        const pair = commonPair(selected, table, modes[0]);
        if (pair) {
          modeDrafts.current.set(modeDraftKey(selected, modes[0]), pair);
          setMake(pair[0]);
          setRelease(pair[1]);
        }
      }
    };
    const changingMode = triggerMode !== null && [...selected].some(i => map[i]?.mode !== triggerMode);
    const fixedValid = [...selected].every(i => {
      const k = map[i];
      if (!k) return false;
      if ((triggerMode ?? k.mode) !== 1) return true;
      const m = writeMake ? Number(make) : k.make,
        b = writeRelease ? Number(release) : k.break;
      return m >= .2 && m <= 3.4 && b >= .1 && b < m;
    });
    const canApply = connected && !busy && !writeLock && editable && (writeMake || writeRelease) && (!writeMake || valid(make)) && (!writeRelease || valid(release)) && fixedValid && (!changingMode || writeMake && writeRelease);
    const forget = () => {
      setPoints(null);
      setManaged(null);
      setMt(null);
      setToggle(null);
      setDks(null);
      setSocd(null);
      setBindingIndices([]);
      setSocdReview(null);
      setRgb(null);
      setSelected(new Set());
      setKeys([]);
      setKeymap([]);
      setVersion(null);
    };
    // Calls of the firmware screen: they say themselves what happened.
    const work = async (name, ...args) => {
      if (running.current) return null;
      safetyEpoch.current++;
      running.current = true;
      setBusy(true);
      try {
        return await window.pywebview.api[name](...args);
      } catch (e) {
        return {
          ok: false,
          error: String(e.message || e)
        };
      } finally {
        try {
          takeSafety(await window.pywebview.api.safety_status());
        } catch (e) {/* the next look tells */}
        running.current = false;
        setBusy(false);
      }
    };
    const invoke = async (name, ...args) => {
      if (running.current) return;
      safetyEpoch.current++;
      if (writeLock && writesHardware.has(name)) {
        setStatus("Write Lock: hardware writes blocked. Check the keyboard in the stock configurator.");
        return false;
      }
      running.current = true;
      setBusy(true);
      setConfirm(false);
      setProfileMatch(null);
      let applyOutcome = 'not_started';
      setApplyError(old => old?.outcome === 'unknown' || old?.outcome === 'verified' ? old : null);
      if (writesHardware.has(name)) setActiveProfile(p => p && {
        ...p,
        changed: true
      });
      if (name === 'disconnect' || name === 'manage_profile') setActiveProfile(null);
      try {
        const api = window.pywebview?.api;
        if (typeof api?.[name] !== 'function') throw Error('Native bridge is not ready. Use START-BOOG75.bat.');
        if (name === 'apply') applyOutcome = 'unknown'; // the bridge can lose a reply after delivery
        const r = await api[name](...args, ...(['bindings_apply', 'bindings_remove', 'bindings_recover'].includes(name) ? [true] : []));
        if (r?.ok && r.keys) setApplyError(null);
        if (name === 'apply') applyOutcome = r?.ok ? 'verified' : r?.outcome || 'unknown';
        if (name === 'points_set' || name === 'points_read' || name === 'fine_set' || name === 'crt_set') {
          if (!r?.ok) {
            setPoints(null);
            setStatus(r?.error || 'Unknown device error');
            return false;
          }
          setPoints(r.points);
          setPointsUnsaved(!!r.points.unsaved);
          if (name === 'fine_set') {
            setStatus(lang === 'ru' ? 'Тонкая настройка записана и подтверждена.' : 'The fine settings are written and confirmed.');
            return true;
          }
          if (name === 'crt_set') {
            setStatus((args[1] ? tx('Continuous Rapid Trigger is on, keys: ', 'Continuous Rapid Trigger включён, клавиш: ') : tx('The ordinary Rapid Trigger is on, keys: ', 'Включён обычный Rapid Trigger, клавиш: ')) + r.points.done);
            return true;
          }
          setStatus(name === 'points_read' ? lang === 'ru' ? 'Свои пороги прочитаны.' : 'Own points read.' : (lang === 'ru' ? 'Клавиатура подтвердила порог, клавиш: ' : 'The keyboard confirmed the point, keys: ') + r.points.done);
          return true;
        }
        // The keyboard was reset and had lost these bindings: only the records of the program are gone.
        const gone = r?.ok && r.forgotten?.length ? tx('Not in the keyboard any more, removed from the list: ', 'В клавиатуре уже не было, убраны из списка: ') + bindingNames(r.forgotten) + '. ' : '';
        if (r?.profile_recovery) setProfileRecovery(r.profile_recovery);
        if (r?.layers) setLayers(r.layers);
        if (name.startsWith('layers_')) {
          if (!r?.ok) {
            setStatus(r?.error || 'Unknown device error');
            return false;
          }
          setStatus(name === 'layers_write' ? tx('Written, the keyboard confirmed keys: ', 'Записано, клавиатура подтвердила клавиш: ') + args[0].length : name === 'layers_undo' ? tx('The last write is taken back.', 'Последняя запись отменена.') : args[0] ? tx('Your keys are in the Fn layers again.', 'Ваши клавиши снова в слоях Fn.') : tx('The Fn layers stay as they are.', 'Слои Fn оставлены как есть.'));
          return true;
        }
        if (name === 'match_full_profiles') {
          if (!r?.ok) {
            setStatus(r?.error || 'Profile comparison failed');
            return false;
          }
          setProfileMatch(r);
          setStatus('Profile comparison complete. No settings written.');
          return true;
        }
        if (['preview_full_profile', 'apply_full_profile', 'recover_full_profile', 'save_full_profile', 'manage_profile'].includes(name)) {
          if (!r?.ok) {
            setFullPreview(null);
            setManaged(null);
            setStatus(r?.error || 'Profile operation failed');
            return false;
          }
          if (r.profile_preview) {
            setFullPreview({
              ...r.profile_preview,
              name: r.preview_name
            });
            setStatus('Profile preview ready. Nothing is written until you press “Apply profile”.');
            return true;
          }
          if (r.keys) setKeys(r.keys);
          if (r.rgb) setRgb(r.rgb);
          if (r.keymap) takeKeymap(r);
          if (r.managed) setManaged(r.managed);
          if (r.points) setPoints(r.points);
          if (r.profiles) setProfiles(r.profiles);
          if (r.profile_details) setProfileDetails(r.profile_details);
          if (r.points_incomplete && !r.points) setPoints(null);
          if (['apply_full_profile', 'recover_full_profile'].includes(name)) {
            refreshModeDraft(r.keys, true);
            setTriggerMode(null);
            setStagedPreset(null);
            setModeConsent(false);
          }
          setFullPreview(null);
          setLocalManage(null);
          setProfileAction(null);
          setStatus(r.before_restore ? tx('Saved the keyboard values before automatic restore.', 'Сохранены значения клавиатуры до автоматического восстановления.') : r.warning || {
            apply_full_profile: 'Full profile applied and verified. Retest bindings.',
            recover_full_profile: 'Previous profile restored and verified.',
            save_full_profile: 'Full profile saved on this PC.',
            manage_profile: 'Local profiles updated.'
          }[name]);
          return true;
        }
        if (!r?.ok) {
          if (r?.local_guard) {
            if (name === 'apply') setApplyError({
              outcome: applyOutcome,
              error: r.error
            });
            setStatus(r.error);
            return false;
          }
          if (name.startsWith('bindings_')) {
            setManaged(r?.managed || null);
            setStatus(r?.error || 'Unknown device error');
            return false;
          }
          throw Error(r?.error || 'Unknown device error');
        }
        if (name === 'distances_keep') {
          setStatus(tx('Press and Release stay as they are in the keyboard.', 'Press и Release оставлены как в клавиатуре.'));
          return true;
        }
        if (r.managed) {
          setManaged(r.managed);
          if (r.keys) setKeys(r.keys);
          if (r.binding_indices) setBindingIndices(r.binding_indices);
          if (r.dks_targets) setDksTargets(r.dks_targets);
          if (r.dks_outputs) setDksOutputs(r.dks_outputs);
          setStatus(r.warning || gone || (name === 'bindings_status' ? 'Local binding journal read.' : name === 'bindings_resync' ? 'Resynced locally. Archive: ' + r.managed.resync_archive : name === 'bindings_switch' ? args[1] ? tx('The assignment is on. Check the key in work.', 'Назначение включено. Проверьте клавишу в работе.') : tx('The assignment is off and stays in the list.', 'Назначение выключено и осталось в списке.') : name === 'bindings_off_save' ? tx('Saved. The assignment stays off.', 'Сохранено. Назначение остаётся выключенным.') : name === 'bindings_off_remove' ? tx('Removed from the list.', 'Убрано из списка.') : 'Managed operation complete; verify physical behavior.'));
          return true;
        }
        if (r.socd) {
          setSocd(r.socd);
          if (name === 'socd_status' && r.socd.pair) {
            setPair(r.socd.pair);
            setBindingMode(r.socd.mode || 'socd');
            setSocdPriority(r.socd.priority);
            setSocdAlt(r.socd.alternative);
            setPick(0);
          }
        }
        if (r.binding_indices) setBindingIndices(r.binding_indices);
        if (r.dks) setDks(r.dks);
        if (r.mt) setMt(r.mt);
        if (r.toggle) setToggle(r.toggle);
        if (['mt_apply', 'toggle_apply', 'extra_clear'].includes(name)) {
          if (r.keys) setKeys(r.keys);
          setStatus(name === 'extra_clear' ? 'Saved configuration verified. Test physical behavior.' : 'Advanced write verified. Test physical behavior.');
          return true;
        }
        if (r.dks_targets) setDksTargets(r.dks_targets);
        if (r.dks_outputs) setDksOutputs(r.dks_outputs);
        if (name.startsWith('dks_')) {
          setStatus(name === 'dks_status' ? 'Local DKS journal read.' : name === 'dks_apply' ? 'DKS command acknowledged; keymap verified. Test physical behavior.' : 'Original DKS keymap verified; slot unlinked.');
          return true;
        }
        if (name === 'socd_status' || name === 'socd_apply' || name === 'socd_clear') {
          setStatus(name === 'socd_status' ? 'Local binding journal read.' : name === 'socd_apply' ? 'Binding command acknowledged. Verify physical behaviour.' : 'Removal acknowledged and keymap verified. Test both keys independently.');
          return true;
        }
        if (r.keys) setKeys(r.keys);
        // Own points belong to the same picture of the keyboard. Other firmware just has none.
        if (['read', 'apply', 'distances_restore'].includes(name) && typeof api.points_read === 'function') {
          const p = await api.points_read();
          setPoints(p?.ok ? p.points : null);
        }
        if (r.layout) setLayout(r.layout);
        if (r.rgb) setRgb(r.rgb);
        if (r.profiles) setProfiles(r.profiles);
        if (r.profile_details) setProfileDetails(r.profile_details);
        if (r.version) setVersion(r.version);
        if (r.keymap) takeKeymap(r);
        if (['read', 'apply', 'disconnect', 'load_profile', 'distances_restore'].includes(name)) {
          refreshModeDraft(r.keys, name === 'disconnect' || name === 'load_profile');
          setStagedPreset(null);
          setTriggerMode(null);
          setModeConsent(false);
        }
        if (name === 'disconnect') forget();
        if (name === 'export_profile') {
          setProfileText(r.profile_text);
          setStatus('Profile exported as JSON. Copy the text below.');
          return;
        }
        if (name === 'import_profile') {
          setProfileAction(null);
          setStatus('Profile imported locally. Nothing written to keyboard.');
          return;
        }
        if (name === 'usb_trace_report') {
          setUsbText(r.usb_text);
          setUsbPath(r.usb_path);
          setStatus(r.usb_path ? tx('USB trace saved.', 'Журнал USB сохранён.') : 'USB trace collected; copy the JSON below.');
          return true;
        }
        if (name === 'diagnostic_snapshot') {
          setDiagnosticText(r.diagnostic_text);
          setUsbPath(r.usb_path);
          setStatus(r.diagnostic_complete ? 'Diagnostic snapshot complete. No settings written.' : 'Partial diagnostic snapshot. Review errors in the report.');
          return;
        }
        if (name === 'list_profiles') {
          setStatus('Local profiles refreshed.');
          return;
        }
        if (name === 'load_profile') {
          setConnected(true);
          setStatus(r.backup || r.rgb_backup ? 'Profile verified. ' + [r.backup, r.rgb_backup].filter(Boolean).join(' · ') : 'Profile already matches keyboard.');
          return;
        }
        if (name === 'diagnostics' || name === 'read_keymap') {
          setConnected(true);
          setStatus(name === 'diagnostics' ? 'Firmware read successfully.' : '81 key assignments read. No writes performed.');
          return;
        }
        if (name === 'remap_keys' || name === 'undo_remap') {
          setConnected(true);
          setStatus(name === 'undo_remap' ? 'Original keymap restored and verified.' : r.backup ? 'Keymap verified. Backup: ' + r.backup : 'No changes needed.');
          return;
        }
        if (name === 'read_rgb' || name === 'apply_rgb') {
          setConnected(true);
          setStatus(name === 'read_rgb' ? 'RGB settings read successfully.' : r.backup ? 'RGB verified. Backup: ' + r.backup : 'RGB already matches keyboard.');
          return;
        }
        setConnected(name !== 'disconnect');
        if (name === 'apply' && r.kept?.length) {
          const names = bindingNames(r.kept.map(k => ({
            kind: k.kind,
            target: k.index
          })));
          setStatus((r.backup ? tx('Written and verified. Not changed: ', 'Записано и проверено. Не изменены: ') : tx('No changes needed. Left alone: ', 'Менять нечего. Не изменены: ')) + names);
          return true;
        }
        if (name === 'apply' && gone) {
          setManaged(null);
          setStatus(gone + (r.backup ? tx('Written, all 81 keys verified.', 'Записано, проверена 81 клавиша.') : tx('No changes needed.', 'Менять нечего.')));
          return true;
        }
        setStatus(['apply', 'distances_restore'].includes(name) ? r.backup ? `Verified all 81 keys. Backup: ${r.backup}` : 'No changes needed.' : name === 'disconnect' ? 'Disconnected.' : 'Read complete · 81 keys.');
        return true;
      } catch (e) {
        if (name === 'apply') setApplyError({
          outcome: applyOutcome,
          error: String(e.message || e)
        });
        if (name.startsWith('points_')) {
          setPoints(null);
          setStatus(String(e.message || e));
          return false;
        }
        if (name === 'usb_trace_report') {
          setStatus(String(e.message || e));
          return false;
        }
        if (name.startsWith('bindings_')) {
          setManaged(null);
          setStatus(String(e.message || e));
          return false;
        }
        if (['mt_apply', 'toggle_apply', 'extra_clear'].includes(name)) {
          setMt(null);
          setToggle(null);
          setSocd(null);
          setDks(null);
          setStatus(String(e.message || e));
          return false;
        }
        if (name.startsWith('dks_')) {
          setDks(null);
          setStatus(String(e.message || e));
          return false;
        }
        if (name.startsWith('socd_')) {
          setMt(null);
          setToggle(null);
          setSocd(null);
          setStatus(String(e.message || e));
          return false;
        }
        if (['read_rgb', 'apply_rgb', 'load_profile'].includes(name)) setRgb(null);
        if (['read_keymap', 'remap_keys', 'undo_remap'].includes(name)) {
          setKeymap([]);
          setRemapIndices([]);
        }
        if (name === 'diagnostics') setVersion(null);
        if (!['list_profiles', 'import_profile', 'export_profile', 'diagnostic_snapshot'].includes(name)) setConnected(false);
        setStatus(String(e.message || e));
        return false;
      } finally {
        try {
          const api = window.pywebview?.api;
          if (typeof api?.safety_status === 'function') {
            const safety = await api.safety_status();
            takeSafety(safety);
            if (safety?.locked) {
              setWriteLock(safety.reason || 'Communication fault');
              setRgbConfirm(false);
              setSocdConsent(false);
            }
          }
        } catch (e) {/* the native transport remains authoritative */}
        running.current = false;
        setBusy(false);
      }
    };
    const [retryPending, setRetryPending] = useState(false);
    // A manual action cancels startup retries and the current update's pending read.
    const updateRetry = useRef(null);
    const safetyEpoch = useRef(0),
      manualPause = useRef(false);
    const cancelUpdateRetry = () => {
      clearTimeout(updateRetry.current?.timer);
      setRetryPending(false);
      updateRetry.current = null;
    };
    const call = async (name, ...args) => {
      autoCancelled.current = true;
      cancelUpdateRetry();
      if (name === 'disconnect') {
        manualPause.current = true;
        setDepthPaused(true);
      }
      const ok = await invoke(name, ...args);
      if (name === 'read' && ok) {
        manualPause.current = false;
        setDepthPaused(false);
      }
      return ok;
    };
    useEffect(() => {
      if (!autoConnect) return;
      let disposed = false,
        timer = null,
        attempts = 0,
        pending = false;
      const deadline = Date.now() + 15000;
      const stop = () => {
        disposed = true;
        clearTimeout(timer);
        window.removeEventListener('pywebviewready', ready);
      };
      const ready = async () => {
        if (disposed || pending) return;
        clearTimeout(timer);
        if (autoCancelled.current) {
          stop();
          return;
        }
        if (Date.now() >= deadline || attempts >= 3) {
          stop();
          return;
        }
        if (typeof window.pywebview?.api?.read !== 'function' || running.current) {
          timer = setTimeout(ready, 250);
          return;
        }
        pending = true;
        attempts++;
        const ok = await invoke('read');
        pending = false;
        if (disposed || autoCancelled.current || ok || attempts >= 3) {
          stop();
          return;
        }
        // Retry reads only. Do not retry writes or reconnect after user actions.
        timer = setTimeout(ready, 1000);
      };
      window.addEventListener('pywebviewready', ready);
      ready();
      return stop;
    }, []);
    // The keyboard may be replugged or get new firmware while the window is open. Memory of the program only, no USB.
    useEffect(() => {
      let pending = false,
        alive = true;
      const timer = setInterval(async () => {
        if (!alive || pending || !asked.current || document.hidden || running.current || typeof window.pywebview?.api?.safety_status !== 'function') return;
        const epoch = safetyEpoch.current;
        pending = true;
        try {
          const safety = await window.pywebview.api.safety_status();
          if (alive && epoch === safetyEpoch.current && !running.current && safety?.ok) takeSafety(safety);
        } catch {/* the next look tells */} finally {
          pending = false;
        }
      }, 3000);
      return () => {
        alive = false;
        clearInterval(timer);
      };
    }, []);
    // The keyboard is away for an update: what the window shows is no longer true. When it is back, read it once.
    const away = useRef(null),
      times = useRef(null);
    useEffect(() => {
      const seen = times.current,
        done = update?.times ?? seen;
      if (seen !== null && done < seen) return;
      const now = update?.state || null,
        before = away.current;
      away.current = now;
      times.current = done;
      if (manualPause.current) return;
      const missed = seen !== null && done > seen && !before; // it began and ended while the window was hidden and asked for nothing
      if (now && !before || missed) {
        setConnected(false);
        setActiveProfile(null);
        forget();
        setStatus('');
      }
      if (now || !(before || missed)) return;
      // Check identity both after the first read and when an already queued timer runs.
      const retry = {
        timer: null
      };
      updateRetry.current = retry;
      invoke('read').then(ok => {
        if (updateRetry.current !== retry) return;
        if (ok) {
          updateRetry.current = null;
          return;
        }
        setRetryPending(true);
        retry.timer = setTimeout(() => {
          if (updateRetry.current !== retry) return;
          updateRetry.current = null;
          setRetryPending(false);
          invoke('read');
        }, 3000);
      });
      return cancelUpdateRetry;
    }, [update?.state, update?.times]);
    const toggle = i => {
      if (busy) return;
      if (selected.size === 0 && !stagedPreset && triggerMode === null && map[i]) {
        setMake(map[i].make.toFixed(1));
        setRelease(map[i].break.toFixed(1));
      }
      setSelected(old => {
        const next = new Set(old);
        if (next.has(i)) next.delete(i);else next.add(i);
        return next;
      });
    };
    useEffect(() => {
      setConfirm(false);
      setModeConsent(false);
    }, [selected, make, release, writeMake, writeRelease, triggerMode]);
    useEffect(() => {
      if ([...selected].some(i => map[i] && map[i].make !== map[i].break)) setSplit(true);
    }, [selected]);
    const selectGroup = codes => selectKeys(layout.filter(k => codes.includes(k.code)).map(k => Number(k.index)));
    const selectKeys = (list, add = false) => {
      setConfirm(false);
      const next = new Set([...(add ? selected : []), ...list.filter(i => [1, 2].includes(map[i]?.mode))]);
      if (triggerMode === null && !stagedPreset) {
        const modes = [...new Set([...next].map(i => map[i]?.mode))];
        const pair = modes.length === 1 ? commonPair(next, map, modes[0]) : null;
        if (pair) {
          setMake(pair[0]);
          setRelease(pair[1]);
        }
      }
      setSelected(next);
    };
    const selectEditable = () => {
      const next = new Set(keys.filter(k => [1, 2].includes(k.mode)).map(k => k.index));
      const modes = [...new Set([...next].map(i => map[i]?.mode))];
      if (triggerMode === null && !stagedPreset && modes.length === 1) {
        const pair = commonPair(next, map, modes[0]);
        if (pair) {
          setMake(pair[0]);
          setRelease(pair[1]);
        }
      }
      setSelected(next);
    };
    const selectWASD = () => selectGroup(['KeyW', 'KeyA', 'KeyS', 'KeyD']);
    const stagePreset = preset => {
      rememberModeDraft();
      setSplit(true);
      setTriggerMode(2);
      setStagedPreset(preset.name);
      setConfirm(false);
      setMake(preset.make);
      setRelease(preset.release);
      setWriteMake(true);
      setWriteRelease(true);
    };
    // ---- Window 2.0. Places of every function: docs/UI-2.0.md ----
    const tx = (en, ru) => lang === 'ru' ? ru : en;
    const bridge = name => typeof window.pywebview?.api?.[name] === 'function';
    const buttonClass = 'a2-btn',
      cardClass = 'a2-card';
    const chosen = (...on) => buttonClass + (on.every(Boolean) ? ' ring-2 ring-[var(--accent)]' : '');
    // Not by loss of focus: a button that is disabled while the program works loses it too.
    const menuBox = useRef(null);
    useEffect(() => {
      if (!menu) return;
      const away = e => {
        if (e.key === 'Escape' || e.type === 'pointerdown' && !menuBox.current?.contains(e.target)) setMenu(false);
      };
      window.addEventListener('pointerdown', away);
      window.addEventListener('keydown', away);
      return () => {
        window.removeEventListener('pointerdown', away);
        window.removeEventListener('keydown', away);
      };
    }, [menu]);
    const enterMemory = () => {
      setRgb(null);
      if (connected) call('read_rgb');
    };
    const go = id => {
      if (fullPreview) setStatus(tx('Cancelled. Nothing is written.', 'Отменено. Ничего не записано.'));
      setTab(id);
      setMenu(false);
      setConfirm(false);
      setProfileAction(null);
      setFullPreview(null);
      setLocalManage(null);
      setRgbConfirm(false);
      setSocdReview(null);
      if (id !== 'remap') setRemapStart(null);
      setSocdConsent(false);
      if (id === 'advanced') {
        const supported = bridge('bindings_status');
        setManagedAvailable(supported);
        call(supported ? 'bindings_status' : 'socd_status');
      }
      if (id === 'profiles') call('list_profiles');
      if (id === 'lighting' && tab !== 'lighting' && lightingPage === 'memory') enterMemory();
      if (['remap', 'macros'].includes(id) && connected && !keymap.length) call('read_keymap');
      // The names of all keys do not need the keyboard: macros can be made without it.
      if (id === 'macros' && !remapOptions.length && bridge('key_options')) window.pywebview.api.key_options().then(r => {
        if (r?.ok) setRemapOptions(old => old.length ? old : r.options);
      }).catch(() => {});
      if (id === 'macros' && !managed && bridge('bindings_status')) window.pywebview.api.bindings_status().then(r => {
        if (r?.managed) setManaged(old => old || r.managed);
      }).catch(() => {});
    };
    const openLighting = page => {
      setLightingPage(page);
      setRgbConfirm(false);
      setRgb(null);
      if (page === 'memory') enterMemory();
    };
    const section = BOOG75_SECTIONS.find(s => s.groups.some(g => g.items.some(([id]) => id === tab)));
    const own = i => points?.state === 'ready' && map[i]?.mode === 2 ? points.values[i] || 0 : 0;
    const firstPoint = i => own(i) ? own(i) === 35 ? .15 : own(i) / 10 : map[i]?.make;
    // A preset is Press and Release. Keys with their own first press point would still act there first, so it goes together with the preset (26.12.2026).
    const kept = i => points.values[i] === 35 ? .15 : points.values[i] / 10;
    const presetOwn = stagedPreset && points?.state === 'ready' ? [...selected].filter(i => points.values[i] && (points.eligible?.includes(i) || map[i]?.mode === 1) && kept(i) !== Number(make)) : [],
      presetMoves = presetFirst && presetOwn.length > 0;
    const presetNow = [...new Set(presetOwn.map(kept))].sort((a, b) => a - b).map(v => boog75Num(lang, String(v))).join(', ');
    const applyDraft = async () => {
      const first = presetMoves ? presetOwn : [],
        count = selected.size;
      setConfirm(false);
      if ((await call('apply', [...selected], writeMake ? make : null, writeRelease ? release : null, ...(changingMode ? [triggerMode, true] : []))) !== true || !first.length) return;
      const done = (await call('points_set', first, 0)) === true;
      setStatus(done ? tx('Preset written and verified, the first press too. Keys: ', 'Пресет записан и проверен, первое нажатие тоже. Клавиш: ') + count : tx('Press and Release are written, but the first press point is not. Set it on the “Actuation point” screen.', 'Press и Release записаны, а порог первого нажатия нет. Задайте его на экране «Точка срабатывания».'));
    };
    // Only firmware R132 and newer answers "ready", and of these only R134 is on the keyboard.
    const wary = points?.fine?.state === 'ready' && keys.some(k => k.mode === 2 && firstPoint(k.index) < .2);
    const tone = v => Number.isFinite(v) ? 1 - Math.sqrt(Math.min(4, Math.max(0, v)) / 4) : 0;
    const offText = 'RT ' + tx('off', 'выкл');
    // FPP, first press point: the depth of the first press. Bright if the key has its own, faint if it is the same as Press.
    const fpp = i => points?.state === 'ready' && map[i]?.mode === 2 ? {
      side: own(i) === 35 ? '.15' : own(i) ? window.AetherBoog75Point(own(i)) : map[i].make.toFixed(1),
      faint: !own(i)
    } : {};
    // On the key: mode, FPP, name, Press/Release.
    const rtView = (i, k) => {
      const v = map[i];
      return {
        ...fpp(i),
        corners: true,
        badge: !v ? '' : v.mode === 1 ? 'RT OFF' : v.mode === 2 ? points?.crt?.state === 'ready' && !points.crt.off.includes(i) ? 'CRT' : 'RT ON' : '0x' + v.mode.toString(16),
        off: v?.mode === 1,
        main: v ? `${v.make.toFixed(1)}/${v.break.toFixed(1)}` : '—',
        tone: v?.mode === 2 ? tone(Math.min(v.make, v.break)) : undefined,
        dim: !!v && ![1, 2].includes(v.mode)
      };
    };
    const actuationView = (i, k) => ({
      ...rtView(i, k),
      tone: map[i] ? tone(firstPoint(i)) : undefined
    });
    const pointView = (i, k) => {
      const v = map[i];
      return {
        top: v ? own(i) ? window.AetherBoog75Point(own(i)) : v.make.toFixed(1) : '—',
        low: !v ? '' : v.mode === 1 ? offText : own(i) ? tx('own', 'свой') : '',
        tone: v ? tone(firstPoint(i)) : undefined,
        dim: !!v && ![1, 2].includes(v.mode)
      };
    };
    const sameAs = i => {
      const v = map[i];
      if (!v) return;
      const same = k => tab === 'actuation' ? k.mode === v.mode && firstPoint(k.index) === firstPoint(i) : k.mode === v.mode && k.make === v.make && k.break === v.break;
      selectKeys(keys.filter(same).map(k => k.index));
    };
    const fineView = (i, k) => {
      const f = points?.fine,
        on = f?.state === 'ready',
        marks = [on && f.adaptive.on && f.adaptive.keys.includes(i) && !(points.crt?.state === 'ready' && points.crt.off.includes(i)) && 'A', on && f.bottom.on && f.bottom.keys.includes(i) && tx('D', 'Д')].filter(Boolean);
      return {
        ...pointView(i, k),
        low: marks.join(' '),
        tone: marks.length ? 1 : undefined
      };
    };
    const clearKeys = () => {
      setSelected(new Set());
      setStagedPreset(null);
      setTriggerMode(null);
    };
    const legend = /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-center text-[var(--text-dim)]",
      "data-testid": "key-legend",
      "data-board-note": ""
    }, points?.state === 'ready' ? tx('At the top: Rapid Trigger and FPP, the depth of the first press (bright if the key has its own). Below: Press/Release', 'Вверху: Rapid Trigger и FPP, глубина первого нажатия (яркая, если у клавиши свой порог). Внизу: Press/Release') : tx('At the top: Rapid Trigger. Below: Press/Release', 'Вверху: Rapid Trigger. Внизу: Press/Release'));
    const board = view => /*#__PURE__*/React.createElement(React.Fragment, null, layout.length ? /*#__PURE__*/React.createElement(window.AetherBoog75Board, {
      layout: layout,
      label: tx('Keyboard', 'Клавиатура'),
      view: view,
      selected: selected,
      busy: busy,
      onKey: toggle,
      onClear: themeOpen ? null : () => {
        setConfirm(false);
        clearKeys();
      },
      onArea: connected ? (list, add) => selectKeys(list, add) : null,
      onDouble: (i, same) => same ? sameAs(i) : selectKeys(window.AetherBoog75Group(layout, i))
    }) : /*#__PURE__*/React.createElement("div", {
      className: "a2-case"
    }, /*#__PURE__*/React.createElement("div", {
      className: "grid place-items-center text-[var(--text-dim)]",
      style: {
        height: 200
      }
    }, t("Read keyboard to load its 81 keys."))), /*#__PURE__*/React.createElement("p", {
      className: 'a2-hint' + (selected.size ? ' on' : ''),
      "data-testid": "selected-count",
      "data-board-note": ""
    }, selected.size ? `${tx('Keys selected', 'Выбрано клавиш')}: ${selected.size}` : tx('Choose one or more keys: click, or draw a frame around them', 'Выберите одну или несколько клавиш: щелчком или рамкой')), view !== fineView && layout.length > 0 && legend);
    const head = (title, help) => /*#__PURE__*/React.createElement("div", {
      className: "a2-head"
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-title"
    }, /*#__PURE__*/React.createElement("h1", null, title), help && /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('About this screen', 'Об этом экране'),
      text: help
    })), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !connected,
      onClick: selectEditable
    }, tx('Select all keys', 'Выбрать все клавиши')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !connected,
      onClick: selectWASD
    }, "WASD"), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !connected,
      onClick: () => selectGroup(['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'])
    }, t("Arrows")), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !selected.size && triggerMode === null && !stagedPreset,
      onClick: clearKeys
    }, tx('Clear selection', 'Отменить выбор')));
    const howto = tx('Click a key to choose it. Draw a frame with the mouse to choose several, it may begin beside the keyboard as well. With Ctrl or Shift it adds to the choice. Escape clears the choice. A double click on W, A, S or D chooses these four, on an arrow all arrows, on any other key all keys except them, the space bar and Esc. With Shift it chooses all keys with the same setting. The stronger the colour of a key, the more sensitive it is.', 'Щелчок выбирает клавишу. Рамкой мыши можно выбрать сразу несколько, начинать её можно и рядом с клавиатурой. С Ctrl или Shift она добавляет к выбранным. Escape снимает выбор. Двойной щелчок по W, A, S или D выбирает эти четыре клавиши, по стрелке все стрелки, по любой другой клавише все, кроме них, пробела и Esc. С Shift он выбирает все клавиши с такой же настройкой. Чем сильнее окрашена клавиша, тем она чувствительнее.');
    const dirty = presetMoves || selected.size > 0 && [...selected].some(i => {
      const k = map[i];
      return k && (triggerMode !== null && k.mode !== triggerMode || writeMake && (!valid(make) || Number(make) !== k.make) || writeRelease && (!valid(release) || Number(release) !== k.break));
    });
    const resetDraft = () => {
      const m = actualModes.length === 1 ? actualModes[0] : null,
        pair = m && commonPair(selected, map, m);
      setTriggerMode(null);
      setStagedPreset(null);
      setConfirm(false);
      if (pair) {
        setMake(pair[0]);
        setRelease(pair[1]);
      }
    };
    const setDistance = (setValue, text) => {
      const v = text.replace(',', '.');
      setConfirm(false);
      setStagedPreset(null);
      if (split || fixed) setValue(v);else {
        setMake(v);
        setRelease(v);
        setWriteMake(true);
        setWriteRelease(true);
      }
    };
    const distance = (label, value, setValue, enabled, setEnabled, low) => /*#__PURE__*/React.createElement("div", {
      key: label,
      className: "mt-4"
    }, /*#__PURE__*/React.createElement("label", {
      className: "flex justify-between gap-2 items-center"
    }, /*#__PURE__*/React.createElement("span", {
      className: "font-semibold"
    }, t(label)), /*#__PURE__*/React.createElement("span", {
      className: "flex items-center gap-2 text-xs text-[var(--text-dim)]"
    }, t(enabled ? 'Included in next write' : 'Preserve current values'), /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      "aria-label": t(label) + tx(' — include', ' — записывать'),
      checked: enabled,
      disabled: busy,
      onChange: e => {
        setStagedPreset(null);
        setEnabled(e.target.checked);
      }
    }))), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-3 mt-2 items-center"
    }, /*#__PURE__*/React.createElement("input", {
      "aria-label": t(label),
      className: "flex-1 min-w-0",
      type: "range",
      min: low,
      max: fixed ? "3.4" : "4",
      step: "0.1",
      value: valid(value) ? value : '1.0',
      disabled: !enabled || busy,
      onChange: e => setDistance(setValue, Number(e.target.value).toFixed(1))
    }), /*#__PURE__*/React.createElement("input", {
      "aria-label": t(label) + tx(' value', ' — значение'),
      className: "a2-num font-mono",
      type: "text",
      inputMode: "decimal",
      "aria-invalid": !valid(value),
      value: boog75Num(lang, value),
      disabled: !enabled || busy,
      onChange: e => setDistance(setValue, e.target.value),
      onKeyDown: e => {
        if (!valid(value) || !['ArrowUp', 'ArrowDown'].includes(e.key)) return;
        e.preventDefault();
        const next = Number(value) * 10 + (e.key === 'ArrowUp' ? 1 : -1);
        if (next >= Number(low) * 10 && next <= (fixed ? 34 : 40)) setDistance(setValue, (next / 10).toFixed(1));
      }
    }), " ", t("mm")), enabled && !valid(value) && /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-amber-400 mt-1"
    }, tx('Use a decimal point or comma and a step of 0.1 mm.', 'Используйте точку или запятую и шаг 0,1 мм.')), /*#__PURE__*/React.createElement("div", {
      className: "a2-ends mt-1",
      style: {
        marginRight: 120
      }
    }, /*#__PURE__*/React.createElement("span", null, tx('More sensitive', 'Чувствительнее')), /*#__PURE__*/React.createElement("span", null, tx('Less sensitive', 'Грубее'))));
    const pairOfSliders = fixed ? [["Actuation Point", make, setMake, writeMake, setWriteMake, "0.2"], ["Release Point", release, setRelease, writeRelease, setWriteRelease, "0.1"]] : split ? [["Press", make, setMake, writeMake, setWriteMake, "0.1"], ["Release", release, setRelease, writeRelease, setWriteRelease, "0.1"]] : [["Sensitivity", make, setMake, writeMake, setWriteMake, "0.1"]];
    const fixedError = !fixedValid && selected.size > 0 && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "mt-3 text-sm text-red-400"
    }, tx('With RT off the press point must be 0.2–3.4 mm, and the release point must be above it.', 'При выключенном RT точка нажатия должна быть 0,2–3,4 мм, а точка отпускания выше неё.'));
    const live = /*#__PURE__*/React.createElement(Boog75Live, {
      lang: lang,
      busy: busy,
      depthPaused: depthPaused,
      buttonClass: buttonClass,
      cardClass: cardClass,
      layout: layout,
      chosen: [...selected].slice(0, 4),
      mark: i => map[i] ? firstPoint(i) : null
    });
    const count = mode => keys.filter(k => k.mode === mode).length;
    const pointCard = bridge('points_set') && !fixed && /*#__PURE__*/React.createElement(Boog75Points, {
      lang,
      points,
      selected,
      layout,
      busy,
      connected,
      writeLock,
      call,
      setPoints,
      setStatus,
      buttonClass,
      cardClass,
      wary
    });
    const fixedCard = /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      "data-testid": "fixed-card"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "flex items-center gap-2"
    }, tx('Fixed points', 'Фиксированные точки'), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('What is “Fixed points”?', 'Что такое «Фиксированные точки»?'),
      text: tx('An ordinary key without Rapid Trigger: it acts at one depth and is released at another, whichever way the finger moves.\n\nIt suits keys where a chance press is worse than a slow one. While a key uses Rapid Trigger, nothing here works for it.', 'Обычная клавиша без Rapid Trigger: срабатывает на одной глубине, а отпускается на другой, куда бы ни шёл палец.\n\nПодходит клавишам, где случайное нажатие хуже медленного. Пока у клавиши включён Rapid Trigger, здесь для неё ничего не действует.')
    })), /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)] mt-1"
    }, tx('For keys with Rapid Trigger off: one depth to press, one to release.', 'Для клавиш с выключенным Rapid Trigger: одна глубина для нажатия, другая для отпускания.')), fixed ? /*#__PURE__*/React.createElement(React.Fragment, null, pairOfSliders.map(r => distance(...r)), fixedError) : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3"
    }, selected.size ? tx('The selected keys use Rapid Trigger.', 'У выбранных клавиш включён Rapid Trigger.') : tx('Choose keys first.', 'Сначала выберите клавиши.')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-3',
      disabled: busy || !editable,
      onClick: () => chooseTriggerMode(1)
    }, tx('Turn Rapid Trigger off for them', 'Выключить у них Rapid Trigger'))), triggerMode === 1 && /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-3',
      disabled: busy,
      onClick: resetDraft
    }, tx('Keep Rapid Trigger', 'Оставить Rapid Trigger')));
    const enableCard = /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, tx('Turn Rapid Trigger on', 'Включить Rapid Trigger')), /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)] mt-1"
    }, tx('The key answers to the direction of your finger, not to one fixed depth.', 'Клавиша отвечает на направление движения пальца, а не на одну глубину.')), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2 flex-wrap mt-3"
    }, [[null, 'Keep current mode'], [1, 'RT Off'], [2, 'RT On']].map(([m, label]) => /*#__PURE__*/React.createElement("button", {
      key: label,
      "aria-pressed": triggerMode === m,
      className: chosen(triggerMode === m),
      disabled: busy,
      onClick: () => chooseTriggerMode(m)
    }, t(label)))), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3"
    }, tx('Selected keys now: ', 'Сейчас у выбранных: '), /*#__PURE__*/React.createElement("b", null, actualModes.length === 1 ? actualModes[0] === 1 ? t('RT Off') : actualModes[0] === 2 ? t('RT On') : tx('unknown mode', 'неизвестный режим') : actualModes.length ? tx('mixed', 'по-разному') : '—')), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, tx('On for keys: ', 'Включён у клавиш: '), /*#__PURE__*/React.createElement("b", {
      className: "font-mono"
    }, count(2))), /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-[var(--text-dim)] mt-3"
    }, tx('Before mixing RT On and Off, turn off Advanced Keys, SOCD and Rappy Snappy.', 'Чтобы у одних клавиш RT был включён, а у других выключен, сначала уберите расширенные клавиши, SOCD и Rappy Snappy.')));
    const sensitivityCard = /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, tx('Sensitivity', 'Чувствительность')), fixed ? /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3"
    }, tx('Rapid Trigger is off for these keys. Their points are on the “Actuation point” screen.', 'У этих клавиш Rapid Trigger выключен. Их точки на экране «Точка срабатывания».')) : /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "flex items-center justify-between gap-3 mt-3 text-sm"
    }, /*#__PURE__*/React.createElement("span", null, tx('Separate Press and Release', 'Press и Release раздельно')), /*#__PURE__*/React.createElement(window.AetherBoog75Switch, {
      label: tx('Separate Press and Release', 'Press и Release раздельно'),
      checked: split,
      disabled: busy,
      onChange: on => {
        setSplit(on);
        if (!on) {
          setStagedPreset(null);
          setRelease(make);
          setWriteMake(true);
          setWriteRelease(true);
        }
      }
    })), pairOfSliders.map(r => distance(...r))), fixedError);
    const applyNotice = applyError && (applyError.outcome === 'not_started' ? tx('Not written.', 'Не записано.') : applyError.outcome === 'restored' ? tx('Original values restored and verified.', 'Исходные значения восстановлены и проверены.') : applyError.outcome === 'verified' ? tx('Write verified. A later step failed. Use “Connect / Read” to refresh the values.', 'Запись подтверждена. Ошибка на следующем этапе. Нажмите «Подключить / считать», чтобы обновить значения.') : tx('Write unconfirmed. Changes may be partial. Use “Connect / Read” to check the keyboard.', 'Запись не подтверждена. Изменения могли примениться частично. Нажмите «Подключить / считать», чтобы проверить значения в клавиатуре.'));
    const applyBar = /*#__PURE__*/React.createElement("section", {
      className: "a2-apply",
      "data-testid": "apply-bar"
    }, selected.size > 0 && !editable && /*#__PURE__*/React.createElement("p", {
      className: "text-sm mb-2 text-amber-400"
    }, tx('The selection has an unread key or an unsupported mode. Writing is blocked.', 'Среди выбранных есть непрочитанная клавиша или неизвестный режим. Запись запрещена.')), applyError && /*#__PURE__*/React.createElement("p", {
      role: "alert",
      className: "text-sm mb-2 text-red-400"
    }, /*#__PURE__*/React.createElement("b", null, applyNotice), " ", boog75Status(lang, applyError.error)), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3"
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm flex-1 min-w-[240px]"
    }, /*#__PURE__*/React.createElement("b", null, !selected.size ? tx('No keys selected', 'Клавиши не выбраны') : applyError ? tx('Requested values', 'Заданные значения') : dirty ? tx('Not written to the keyboard yet', 'Ещё не записано в клавиатуру') : tx('Same as in the keyboard', 'Как в клавиатуре')), selected.size > 0 && /*#__PURE__*/React.createElement(React.Fragment, null, " \xB7 ", tx('keys', 'клавиш'), ": ", selected.size, " \xB7 ", writeMake ? `${t(fixed ? 'Actuation Point' : 'Press')} ${boog75Num(lang, make)}` : t('Press unchanged'), " \xB7 ", writeRelease ? `${t(fixed ? 'Release Point' : 'Release')} ${boog75Num(lang, release)}` : t('Release unchanged'), changingMode ? ` · ${t(triggerMode === 1 ? 'RT Off' : 'RT On')}` : '')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !dirty && triggerMode === null && !stagedPreset,
      onClick: resetDraft
    }, tx('Discard', 'Сбросить')), /*#__PURE__*/React.createElement("button", {
      disabled: !canApply,
      className: buttonClass + ' go',
      onClick: () => setConfirm(true)
    }, t("Review & Apply"))), confirm && /*#__PURE__*/React.createElement("div", {
      className: "mt-3 border-t border-[var(--line)] pt-3"
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, t("Write"), " ", selected.size, " ", t("selected keys:"), " ", writeMake ? `${t(fixed ? 'Actuation Point' : 'Press')} ${boog75Num(lang, make)} ${t('mm')}` : t('Press unchanged'), ", ", writeRelease ? `${t(fixed ? 'Release Point' : 'Release')} ${boog75Num(lang, release)} ${t('mm')}` : t('Release unchanged'), changingMode ? ` · ${t(triggerMode === 1 ? 'RT Off' : 'RT On')}` : tx(' · modes stay', ' · режимы не меняются'), presetMoves && tx(' · first press ', ' · первое нажатие ') + boog75Num(lang, make) + ' ' + t('mm'), t(". All 81 records are backed up and verified. Close other configurators first.")), changingMode && /*#__PURE__*/React.createElement("label", {
      className: "flex gap-2 items-start mt-2 text-sm"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: modeConsent,
      onChange: e => setModeConsent(e.target.checked)
    }), tx('Advanced Keys, SOCD and Rappy Snappy are disabled; other configurators are closed.', 'Расширенные клавиши, SOCD и Rappy Snappy убраны; другие конфигураторы закрыты.')), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: !canApply || changingMode && !modeConsent,
      onClick: applyDraft
    }, t("Confirm write")), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: () => setConfirm(false)
    }, t("Cancel")))));
    const openProfile = n => {
      setProfileName(n);
      setProfileAction(null);
      setFullPreview(null);
      setLocalManage(null);
      page.current?.scrollTo(0, 0);
      profileDetails.find(p => p.name === n)?.full ? call('preview_full_profile', n) : setProfileAction('load');
    };
    const loaded = async (name, ...args) => {
      if ((await call(name, ...args)) !== false) setActiveProfile({
        name: profileName.trim() || fullPreview?.name,
        changed: false
      });
    };
    const bindingNames = list => list.map(r => `${keyText(r.target)} (${{
      mt: 'Mod Tap',
      dks: 'DKS',
      toggle: 'Toggle Key'
    }[r.kind]})`).join(', ');
    const keyText = i => {
      const k = layout.find(l => Number(l.index) === i);
      return !k ? '#' + i : k.code === 'Backquote' ? k.name : window.AetherBoog75Key.name(k);
    }; // a lone ` is lost in a sentence
    const lost = connected && !table?.old && table?.lost || [],
      lostGroups = {};
    const brokenText = table?.broken && (writeLock ? tx('Close Aether completely: the icon near the clock, then Exit. Start it again, connect the keyboard and press “Put back what I had set”.', 'Закройте Aether полностью: значок возле часов, затем «Выход». Запустите его снова, подключите клавиатуру и нажмите «Вернуть заданное».') : !connected || table.old ? tx('Connect the keyboard: the button is in the list on the left. Then press “Put back what I had set” here.', 'Подключите клавиатуру: кнопка в списке слева. Потом нажмите здесь «Вернуть заданное».') : tx('Writing works again. Press “Put back what I had set”.', 'Запись снова открыта. Нажмите «Вернуть заданное».'));
    const brokenWhy = table?.broken && tx(`The link broke off while Aether was writing (${new Date(table.broken).toLocaleString('en-GB')}), so some keys may have got the new numbers and others not.${writeLock ? ' Writing is locked now, so that nothing gets worse.' : ''}`, `Связь прервалась, пока Aether записывал (${new Date(table.broken).toLocaleString('ru-RU')}), поэтому часть клавиш могла получить новые числа, а часть нет.${writeLock ? ' Запись сейчас закрыта, чтобы не сделать хуже.' : ''}`);
    for (const k of lost) (lostGroups[`${k.mode === 1 ? offText + ' ' : ''}${k.make.toFixed(1)}/${k.release.toFixed(1)}`] ??= []).push(k.index);
    const tableCard = table?.broken && (writeLock || !connected || table.old || !lost.length) ? /*#__PURE__*/React.createElement("section", {
      role: "alert",
      className: cardClass,
      "data-testid": "table-broken",
      style: {
        borderColor: '#d99a2b'
      }
    }, /*#__PURE__*/React.createElement("h2", null, tx('Writing Press and Release broke off', 'Запись Press и Release оборвалась')), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, brokenWhy, " ", brokenText)) : connected && table?.old ? /*#__PURE__*/React.createElement("section", {
      role: "status",
      className: cardClass,
      "data-testid": "table-old"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3"
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm flex-1 min-w-[260px]"
    }, tx('The keyboard was away for a moment. The numbers in this window were read before that.', 'Клавиатура ненадолго отключалась. Числа в этом окне прочитаны до этого.')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: busy,
      onClick: () => call('read')
    }, tx('Read again', 'Прочитать снова')))) : lost.length > 0 && /*#__PURE__*/React.createElement("section", {
      role: "alert",
      className: cardClass,
      "data-testid": "table-lost",
      style: {
        borderColor: '#d99a2b'
      }
    }, /*#__PURE__*/React.createElement("h2", null, table.broken ? tx('Writing Press and Release broke off', 'Запись Press и Release оборвалась') : tx('Press and Release are not what you set', 'Press и Release сейчас не те, что вы задали')), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-1"
    }, table.broken ? brokenWhy + ' ' + brokenText + ' ' : table.reset ? tx('All keys of the keyboard are at 1.0/1.0. It is like this after a firmware update. ', 'В клавиатуре у всех клавиш 1.0/1.0. Так бывает после обновления прошивки. ') : tx('It looks as if they were changed outside Aether. ', 'Похоже, их изменили не из Aether. '), tx('Different keys: ', 'Отличаются клавиш: '), lost.length, "."), /*#__PURE__*/React.createElement("div", {
      className: "text-sm mt-2",
      "data-testid": "table-was"
    }, tx('You had set:', 'Было задано:'), Object.entries(lostGroups).sort((a, b) => b[1].length - a[1].length).slice(0, 6).map(([v, list]) => /*#__PURE__*/React.createElement("p", {
      key: v
    }, /*#__PURE__*/React.createElement("b", {
      className: "font-mono"
    }, boog75Num(lang, v), " ", t('mm')), ": ", list.length > 12 ? `${tx('keys', 'клавиш')} ${list.length}` : list.map(keyText).join(', '))), Object.keys(lostGroups).length > 6 && /*#__PURE__*/React.createElement("p", null, tx('and other values', 'и другие значения'))), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: busy || !!writeLock,
      onClick: () => call('distances_restore')
    }, tx('Put back what I had set', 'Вернуть заданное')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => call('distances_keep')
    }, tx('Leave as in the keyboard', 'Оставить как в клавиатуре'))));
    const saveFirmware = async (name, show) => {
      const r = await work('firmware_say', name);
      if (r?.ok && show) {
        setCompareNow(true);
        go('firmware');
      }
    };
    const readFirst = /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, tx('Connect the keyboard: the button is in the list on the left.', 'Подключите клавиатуру: кнопка в списке слева.')));
    return /*#__PURE__*/React.createElement(Boog75Locale.Provider, {
      value: lang
    }, /*#__PURE__*/React.createElement("div", {
      lang: lang,
      className: "boog75-shell a2"
    }, /*#__PURE__*/React.createElement("nav", {
      className: "a2-rail",
      "aria-label": tx('Sections', 'Разделы')
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-logo",
      "aria-hidden": "true"
    }, "\xC6"), BOOG75_SECTIONS.map(s => /*#__PURE__*/React.createElement("button", {
      key: s.id,
      type: "button",
      "data-section": s.id,
      "aria-pressed": section === s,
      disabled: busy,
      className: section === s ? 'on' : '',
      onClick: () => {
        if (section !== s) go(s.groups[0].items[0][0]);
      }
    }, /*#__PURE__*/React.createElement(Boog75Icon, {
      name: s.id
    }), tx(...s.name))), /*#__PURE__*/React.createElement("button", {
      type: "button",
      className: "mt-auto",
      "aria-expanded": !folded,
      onClick: () => {
        setFolded(!folded);
        try {
          localStorage.setItem('boog75-sidebar', folded ? 'open' : 'folded');
        } catch {}
      }
    }, /*#__PURE__*/React.createElement(Boog75Icon, {
      name: folded ? 'unfold' : 'fold'
    }), folded ? tx('Show', 'Показать') : tx('Hide', 'Свернуть'))), !folded && /*#__PURE__*/React.createElement("aside", {
      className: "a2-side"
    }, /*#__PURE__*/React.createElement("h2", null, tx(...section.name)), /*#__PURE__*/React.createElement("div", {
      className: "a2-device"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex items-center gap-2"
    }, /*#__PURE__*/React.createElement("span", {
      className: 'a2-dot' + (connected ? ' on' : '')
    }), /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("b", {
      className: "font-semibold"
    }, "BOOG75 HE"), /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-[var(--text-dim)]"
    }, t(connected ? 'Linked' : 'Offline'), version?.firmware ? ` · ${version.firmware}` : ''))), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + (connected ? '' : ' go'),
      disabled: busy,
      onClick: () => call('read')
    }, t(busy ? 'Working…' : 'Connect / Read')), (connected || retryPending) && /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => call('disconnect')
    }, t("Disconnect"))), section.groups.map((g, n) => /*#__PURE__*/React.createElement(React.Fragment, {
      key: n
    }, /*#__PURE__*/React.createElement("p", {
      className: "a2-group"
    }, tx(...g.name)), g.items.map(([id, name]) => /*#__PURE__*/React.createElement("button", {
      key: id,
      type: "button",
      "data-nav": id,
      "aria-current": tab === id ? 'page' : undefined,
      disabled: busy,
      className: 'a2-nav' + (tab === id ? ' on' : ''),
      onClick: () => go(id)
    }, /*#__PURE__*/React.createElement(Boog75Icon, {
      name: id
    }), tx(...name))))), /*#__PURE__*/React.createElement("p", {
      className: "a2-version"
    }, "Aether 2.19.4")), /*#__PURE__*/React.createElement("div", {
      className: "a2-main"
    }, /*#__PURE__*/React.createElement("header", {
      className: "a2-top"
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-profile",
      ref: menuBox
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      "data-testid": "profile-menu",
      "aria-expanded": menu,
      disabled: busy,
      onClick: () => {
        if (!menu) call('list_profiles');
        setMenu(!menu);
      }
    }, /*#__PURE__*/React.createElement(Boog75Icon, {
      name: "profiles"
    }), /*#__PURE__*/React.createElement("span", {
      className: "min-w-0 flex-1"
    }, /*#__PURE__*/React.createElement("small", null, tx('Profile', 'Профиль'), activeProfile?.changed ? tx(' · changed since', ' · потом изменён') : ''), /*#__PURE__*/React.createElement("b", null, activeProfile?.name || tx('Keyboard settings', 'Настройки клавиатуры'))), /*#__PURE__*/React.createElement("span", {
      "aria-hidden": "true"
    }, "\u25BE")), menu && /*#__PURE__*/React.createElement("div", {
      className: "a2-menu"
    }, profiles.map(n => /*#__PURE__*/React.createElement("button", {
      key: n,
      type: "button",
      disabled: busy,
      onClick: () => {
        setTab('profiles');
        setMenu(false);
        openProfile(n);
      }
    }, n, /*#__PURE__*/React.createElement("span", {
      className: "block text-xs text-[var(--text-dim)]"
    }, profileDetails.find(p => p.name === n)?.full ? tx('Full profile', 'Полный профиль') : t(profileDetails.find(p => p.name === n)?.rgb ? "Performance + RGB" : "Performance only")))), !profiles.length && /*#__PURE__*/React.createElement("p", {
      className: "text-sm p-2"
    }, busy ? t('Working…') : t("No local profiles yet.")), /*#__PURE__*/React.createElement("button", {
      type: "button",
      disabled: busy,
      onClick: () => go('profiles')
    }, /*#__PURE__*/React.createElement("b", null, tx('All profiles', 'Все профили'))))), /*#__PURE__*/React.createElement("p", {
      role: "status",
      className: "a2-status",
      "data-testid": "status"
    }, tab === 'macros' && !busy && !connected ? tx('This page needs no keyboard connection', 'Этой странице не нужно подключение к клавиатуре') : busy ? t('Working…') : boog75Status(lang, status)), /*#__PURE__*/React.createElement(Boog75Caps, {
      tx: tx
    }), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: () => setThemeOpen(true)
    }, t("Theme"))), /*#__PURE__*/React.createElement("main", {
      className: "a2-page",
      ref: page
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-stack",
      style: {
        zoom: Number(scale) / 100
      }
    }, writeLock && /*#__PURE__*/React.createElement("div", {
      role: "alert",
      className: "rounded-xl border border-red-500/60 bg-red-500/10 p-3 text-sm"
    }, /*#__PURE__*/React.createElement("strong", null, tx('Write Lock — hardware writes blocked', 'Блокировка записи: клавиатура не меняется')), /*#__PURE__*/React.createElement("p", null, writeLock), /*#__PURE__*/React.createElement("p", null, table?.broken ? tx('Reading still works. What to do is written below.', 'Чтение продолжает работать. Что делать, написано ниже.') : tx('Reading still works. Check the keyboard in the stock configurator before restarting. Disconnect does not clear this lock.', 'Чтение продолжает работать. Перед перезапуском проверьте клавиатуру в штатном конфигураторе. Отключение эту блокировку не снимает.'))), pointsDamaged && /*#__PURE__*/React.createElement("section", {
      role: "alert",
      "data-testid": "points-damaged",
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, tx('Cannot load points.json', 'Не удалось загрузить points.json')), /*#__PURE__*/React.createElement("p", null, tx('First press edits and automatic restore are blocked. Repair the file and restart, or archive it and start a local copy with automatic restore off.', 'Изменение порогов первого нажатия и автовосстановление заблокированы. Исправьте файл и перезапустите программу либо сохраните оригинал в архиве и создайте локальную копию без автовосстановления.')), recoverPoints ? /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("p", null, tx('Use the last known points or defaults if none were read? The keyboard will not be changed.', 'Использовать последние известные пороги или исходные значения, если чтения не было? Клавиатура не изменится.')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: async () => {
        const r = await work('points_recover_file', true);
        setRecoverPoints(false);
        if (r?.ok) setPoints(p => p && {
          ...p,
          damaged: false,
          auto: false
        });
        setStatus(r?.ok ? tx('Backup saved as ', 'Оригинал сохранён в ') + r.backup : tx('Recovery failed. Check the file and folder permissions.', 'Восстановление не удалось. Проверьте файл и доступ к папке.'));
      }
    }, tx('Archive and create', 'Сохранить оригинал и создать копию')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => setRecoverPoints(false)
    }, tx('Cancel', 'Отмена'))) : /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => setRecoverPoints(true)
    }, tx('Recovery options', 'Варианты восстановления'))), pointsIncomplete && /*#__PURE__*/React.createElement("section", {
      role: "alert",
      "data-testid": "points-incomplete",
      className: cardClass
    }, tx('First press settings may be incomplete. Automatic restore is off. Read the keyboard, then review and apply the profile again or explicitly enable restore to use the local copy.', 'Пороги могли записаться частично. Автовосстановление выключено. Прочитайте клавиатуру и заново проверьте и примените профиль. Чтобы вернуть локальную копию, включите автовосстановление.')), (table?.unsaved || firmware?.unsaved || pointsUnsaved) && /*#__PURE__*/React.createElement("section", {
      role: "alert",
      "data-testid": "local-unsaved",
      className: cardClass,
      style: {
        borderColor: '#d99a2b'
      }
    }, /*#__PURE__*/React.createElement("h2", null, tx('Changes not saved on this PC', 'Изменения не сохранены на компьютере')), pointsUnsaved && /*#__PURE__*/React.createElement("p", null, pointsIncomplete ? tx('Automatic restore is paused. Retry saving the local copy.', 'Автовосстановление приостановлено. Повторите сохранение локальной копии.') : tx('The keyboard confirmed the first press settings. The local copy is out of date.', 'Клавиатура подтвердила настройки первого нажатия. Локальная копия не обновлена.')), table?.unsaved && /*#__PURE__*/React.createElement("p", null, tx('The local copy of Press and Release is out of date.', 'Локальная копия порогов Press и Release не обновлена.')), firmware?.unsaved && /*#__PURE__*/React.createElement("p", null, tx('The firmware label is only in memory.', 'Название прошивки осталось только в памяти программы.')), /*#__PURE__*/React.createElement("p", null, tx('Check free space and folder permissions. Retrying only saves local files.', 'Проверьте свободное место и права на запись в папку. Повторное сохранение затронет только файлы на компьютере.')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-2',
      disabled: busy,
      onClick: () => work('retry_local_save')
    }, tx('Retry saving', 'Повторить сохранение'))), tableCard, /*#__PURE__*/React.createElement(window.AetherBoog75UpdateBanner, {
      lang: lang,
      update: update,
      busy: busy,
      onRelease: () => work('update_release')
    }), firmware?.ask && !update?.state && /*#__PURE__*/React.createElement(window.AetherBoog75FirmwareQuestion, {
      lang: lang,
      firmware: firmware,
      busy: busy,
      onSave: saveFirmware
    }), tab === 'quick' && /*#__PURE__*/React.createElement(React.Fragment, null, board(rtView), head(tx('Quick settings', 'Быстрые настройки'), howto), /*#__PURE__*/React.createElement("div", {
      className: "a2-cards"
    }, pointCard || fixedCard, enableCard, sensitivityCard), /*#__PURE__*/React.createElement("div", {
      className: "a2-cards"
    }, /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, tx('On the keyboard now', 'Сейчас в клавиатуре')), keys.length ? /*#__PURE__*/React.createElement("dl", {
      className: "grid gap-x-4 gap-y-1 text-sm mt-2",
      style: {
        gridTemplateColumns: '1fr auto'
      }
    }, /*#__PURE__*/React.createElement("dt", null, tx('Keys with Rapid Trigger', 'Клавиш с Rapid Trigger')), /*#__PURE__*/React.createElement("dd", {
      className: "font-mono"
    }, count(2)), /*#__PURE__*/React.createElement("dt", null, tx('Keys with fixed points', 'Клавиш с фиксированными точками')), /*#__PURE__*/React.createElement("dd", {
      className: "font-mono"
    }, count(1)), /*#__PURE__*/React.createElement("dt", null, tx('Keys with their own first press point', 'Клавиш со своим порогом первого нажатия')), /*#__PURE__*/React.createElement("dd", {
      className: "font-mono"
    }, points?.state === 'ready' ? points.values.filter(Boolean).length : '—'), /*#__PURE__*/React.createElement("dd", {
      className: "text-[var(--text-dim)]",
      style: {
        gridColumn: '1 / -1'
      },
      "data-testid": "key-count"
    }, tx('The keyboard has 81 keys. Fn never has a first press point of its own, so there are at most 80 here.', 'На клавиатуре 81 клавиша. У Fn своего порога первого нажатия не бывает, поэтому здесь не больше 80.'))) : /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2"
    }, t("Read keyboard to load its 81 keys."))), live), /*#__PURE__*/React.createElement("details", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("summary", {
      className: "cursor-pointer font-semibold"
    }, t("Gaming presets")), /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)] mt-1"
    }, tx('Choose keys, then a preset, then check and apply. Presets are starting points, not measured best values. Low values may cause unwanted presses.', 'Выберите клавиши, затем пресет, потом проверьте и примените. Пресеты это начальные, а не измеренные лучшие значения. Низкие значения могут вызывать случайные нажатия.')), /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-2 lg:grid-cols-4 gap-2 mt-3"
    }, BOOG75_RT_PRESETS.map(p => /*#__PURE__*/React.createElement("button", {
      key: p.name,
      disabled: busy,
      "aria-pressed": stagedPreset === p.name,
      className: chosen(stagedPreset === p.name) + ' text-left',
      onClick: () => stagePreset(p)
    }, /*#__PURE__*/React.createElement("b", {
      className: "block"
    }, t(p.name)), /*#__PURE__*/React.createElement("span", {
      className: "font-mono block mt-1"
    }, boog75Num(lang, p.make), " / ", boog75Num(lang, p.release), " ", t("mm")), /*#__PURE__*/React.createElement("span", {
      className: "block text-xs text-[var(--text-dim)] mt-1"
    }, t(p.note))))), presetOwn.length > 0 && /*#__PURE__*/React.createElement("label", {
      className: "flex gap-2 items-start mt-3 text-sm",
      "data-testid": "preset-first"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      className: "mt-1",
      checked: presetFirst,
      disabled: busy,
      onChange: e => {
        setPresetFirst(e.target.checked);
        setConfirm(false);
      }
    }), /*#__PURE__*/React.createElement("span", null, tx(`First press at ${make} mm too. These keys have their own first press point, ${presetNow} mm now. Without this mark it stays, and the preset changes only the presses after it.`, `Первое нажатие тоже на ${boog75Num(lang, make)} мм. У этих клавиш свой порог первого нажатия, сейчас ${presetNow} мм. Без галочки он останется, и пресет изменит только следующие нажатия.`))), stagedPreset && /*#__PURE__*/React.createElement("p", {
      role: "status",
      className: "text-sm mt-3"
    }, tx('Preset staged', 'Пресет подготовлен'), ": ", t(stagedPreset), " \xB7 ", make, "/", release, " ", t('mm'), " \xB7 ", selected.size ? `${selected.size} ${tx('keys selected', 'клавиш выбрано')}` : tx('Choose keys', 'Выберите клавиши'), " \xB7 ", tx('not written yet', 'ещё не записан'))), applyBar), tab === 'actuation' && /*#__PURE__*/React.createElement(React.Fragment, null, board(actuationView), head(tx('Actuation point', 'Точка срабатывания'), tx('FPP at the top right shows how deep a key must go to act when it was fully released.\n\n', 'FPP справа вверху показывает, на какой глубине клавиша срабатывает, если была полностью отпущена.\n\n') + howto), /*#__PURE__*/React.createElement("div", {
      className: "a2-cards"
    }, pointCard, fixedCard, live), (fixed || triggerMode !== null) && applyBar), tab === 'rt' && /*#__PURE__*/React.createElement(React.Fragment, null, board(rtView), head('Rapid Trigger', tx('The numbers at the bottom of a key: Press / Release in millimetres. At the top: whether Rapid Trigger is on, and FPP, the depth of the first press.\n\nRT On: the key acts after moving down by Press and goes off after moving up by Release, wherever it is. The distances are counted from the point where the key turned. With 4.0 / 4.0 a key goes off only at the top and on again only at the bottom. With firmware R126 and newer the distances are exact, older firmware acts 0.1 mm later than set.\n\nRT Off: fixed points on the “Actuation point” screen.\n\nWith firmware R138 “CRT” on a key means Continuous Rapid Trigger, “RT ON” the ordinary one.\n\n', 'Числа внизу клавиши: Press / Release в миллиметрах. Вверху: включён ли Rapid Trigger и FPP, глубина первого нажатия.\n\nRT включён: клавиша срабатывает, пройдя вниз Press, и отпускается, пройдя вверх Release, где бы она ни была. Расстояния считаются от точки, где клавиша развернулась. При 4,0 / 4,0 клавиша отключится только наверху, а включится снова в самом низу. С прошивкой R126 и новее расстояния точные, с более старыми клавиатура срабатывает на 0,1 мм дальше.\n\nRT выключен: работают фиксированные точки с экрана «Точка срабатывания».\n\nС прошивкой R138 «CRT» на клавише значит Continuous Rapid Trigger, «RT ON» обычный.\n\n') + howto), /*#__PURE__*/React.createElement("div", {
      className: "a2-cards"
    }, enableCard, sensitivityCard, bridge('crt_set') && /*#__PURE__*/React.createElement(window.AetherBoog75Crt, {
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
    }), live), applyBar), tab === 'fine' && /*#__PURE__*/React.createElement(React.Fragment, null, board(fineView), head(tx('Fine tuning', 'Тонкая настройка'), tx('Three settings of firmware R134. While they are off, the keyboard works as before. They have been checked only on a model of the firmware, not on a real keyboard yet.\n\n', 'Три настройки прошивки R134. Пока вы их не включили, клавиатура работает как раньше. Они проверены только на модели прошивки, на настоящей клавиатуре ещё нет.\n\n') + howto), /*#__PURE__*/React.createElement(window.AetherBoog75Fine, {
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
    })), tab === 'remap' && /*#__PURE__*/React.createElement(window.AetherBoog75Remap, {
      key: remapStart?.at || 0,
      lang,
      keymap,
      busy,
      connected,
      writeLock,
      call,
      buttonClass,
      cardClass,
      keyText,
      layout: layout.length ? layout : window.AetherBoog75PreviewLayout,
      options: remapOptions,
      indices: remapIndices,
      taken: remapTaken,
      undo: remapUndo,
      layers: layers,
      onLayers: setLayers,
      start: remapStart,
      onMacros: () => go('macros')
    }), tab === 'macros' && /*#__PURE__*/React.createElement(window.AetherBoog75Macros, {
      lang,
      keymap,
      keyText,
      buttonClass,
      cardClass,
      options: remapOptions,
      bindings: [...(managed?.records || []), ...(managed?.off || []).map(r => ({
        ...r,
        off: true
      }))],
      onAssign: code => {
        setRemapStart({
          at: Date.now(),
          group: 'macros',
          code
        });
        go('remap');
      }
    }), tab === 'lighting' && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "a2-head"
    }, /*#__PURE__*/React.createElement("h1", null, tx('Lighting', 'Подсветка')), /*#__PURE__*/React.createElement(window.AetherBoog75Tabs, {
      label: tx('Lighting pages', 'Страницы подсветки'),
      disabled: busy,
      value: lightingPage,
      onChange: openLighting,
      items: [['effects', tx('Effects', 'Эффекты')], ['memory', tx('Keyboard memory', 'Память клавиатуры')]]
    })), lightingPage === 'effects' && /*#__PURE__*/React.createElement(window.AetherBoog75Light, {
      buttonClass: buttonClass,
      cardClass: cardClass,
      lang: lang
    }), lightingPage === 'memory' && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center gap-3"
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex-1 min-w-[260px]"
    }, /*#__PURE__*/React.createElement("h2", null, tx('Stock light of the keyboard', 'Штатная подсветка клавиатуры')), /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)] mt-1"
    }, tx('It lives in the keyboard and works without Aether. Changes are written only after your confirmation. With firmware R125 and newer every effect here looks plain white, Aether draws them on the “Effects” page.', 'Она хранится в клавиатуре и работает без Aether. Изменения записываются только после вашего подтверждения. С прошивкой R125 и новее любой эффект здесь выглядит как ровный белый свет, сами эффекты рисует Aether на странице «Эффекты».'))), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => {
        setRgbConfirm(false);
        call('read_rgb');
      }
    }, t("Read RGB")))), rgb && /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-2 gap-4"
    }, /*#__PURE__*/React.createElement("label", {
      className: "flex items-center gap-3"
    }, t("Lighting enabled"), " ", /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      disabled: busy,
      checked: rgb.on === 1,
      onChange: e => patchRgb('on', e.target.checked ? 1 : 0)
    })), /*#__PURE__*/React.createElement("label", null, t("Effect"), " ", /*#__PURE__*/React.createElement("select", {
      className: "w-full p-2",
      disabled: busy || !!writeLock || rgb.effect > 6,
      value: rgb.effect,
      onChange: e => patchRgb('effect', Number(e.target.value))
    }, rgb.effect > 6 && /*#__PURE__*/React.createElement("option", {
      value: rgb.effect
    }, tx('Unsupported effect', 'Неизвестный эффект'), " ", rgb.effect, " ", tx('(read only)', '(только чтение)')), effects.map((v, i) => /*#__PURE__*/React.createElement("option", {
      value: i,
      key: i
    }, t(v))))), ['brightness', 'speed'].map(k => /*#__PURE__*/React.createElement("label", {
      key: k
    }, t(k === 'brightness' ? 'Brightness' : 'Speed'), ": ", rgb[k], " / ", k === 'brightness' ? 9 : 3, /*#__PURE__*/React.createElement("input", {
      className: "w-full",
      type: "range",
      min: "0",
      max: k === 'brightness' ? 9 : 3,
      step: "1",
      disabled: busy,
      value: rgb[k],
      onChange: e => patchRgb(k, Number(e.target.value))
    })))), /*#__PURE__*/React.createElement("h2", {
      className: "mt-5"
    }, t("Seven color slots")), /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-[var(--text-dim)]"
    }, t("Active slot:"), " ", rgb.index + 1, t(". Effect may override palette.")), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-3 mt-3"
    }, rgb.colors.map((c, i) => /*#__PURE__*/React.createElement("div", {
      key: i,
      className: "flex flex-col items-center gap-2"
    }, /*#__PURE__*/React.createElement("input", {
      "aria-label": t('Color') + ' ' + (i + 1),
      type: "color",
      className: "h-9 w-14 rounded",
      disabled: busy,
      value: c,
      onChange: e => patchRgb('colors', rgb.colors.map((old, j) => i === j ? e.target.value : old))
    }), /*#__PURE__*/React.createElement("button", {
      className: chosen(rgb.index === i),
      disabled: busy,
      onClick: () => patchRgb('index', i)
    }, rgb.index === i ? t('Active') : `${tx('Slot', 'Слот')} ${i + 1}`)))), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-3 mt-4"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: busy || !connected || !!writeLock || !rgbValid,
      onClick: () => setRgbConfirm(true)
    }, t("Review RGB write")), rgbConfirm && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !connected || !!writeLock || !rgbValid,
      onClick: () => {
        setRgbConfirm(false);
        call('apply_rgb', boog75HardwareRgb(rgb));
      }
    }, t("Confirm RGB write")), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: () => setRgbConfirm(false)
    }, t("Cancel")))), rgbConfirm && /*#__PURE__*/React.createElement("div", {
      className: "mt-3 border border-[var(--line)] rounded-lg p-3 text-sm"
    }, /*#__PURE__*/React.createElement("p", null, t("Current hardware RGB settings will be backed up, written, and read back. Close other configurators first.")), /*#__PURE__*/React.createElement("p", {
      className: "mt-2"
    }, tx('To be written', 'Будет записано'), ": ", rgb.on ? tx('on', 'включена') : tx('off', 'выключена'), " \xB7 ", t(effects[rgb.effect]), " \xB7 ", t('Brightness'), " ", rgb.brightness, "/9 \xB7 ", t('Speed'), " ", rgb.speed, "/3 \xB7 ", t("Active slot:"), " ", rgb.index + 1), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-2 mt-2"
    }, rgb.colors.map((c, i) => /*#__PURE__*/React.createElement("span", {
      key: i,
      title: c,
      className: "text-xs font-mono"
    }, /*#__PURE__*/React.createElement("span", {
      className: "inline-block w-3 h-3 rounded border",
      style: {
        background: c
      }
    }), " ", c))), /*#__PURE__*/React.createElement("p", {
      className: "mt-2 text-xs text-[var(--text-dim)]"
    }, tx('This is stored in the keyboard until the next change. Effects of Aether never write here.', 'Это хранится в клавиатуре до следующего изменения. Эффекты Aether сюда ничего не пишут.')))))), tab === 'profiles' && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "a2-head"
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-title"
    }, /*#__PURE__*/React.createElement("h1", null, tx('My profiles', 'Мои профили')), /*#__PURE__*/React.createElement(window.AetherBoog75Help, {
      label: tx('About this screen', 'Об этом экране'),
      text: tx('Profiles live on this PC. Nothing goes to the keyboard until you confirm it.', 'Профили хранятся на этом компьютере. В клавиатуру ничего не попадает, пока вы не подтвердите.')
    })), bridge('match_full_profiles') && /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !connected || profileRecovery?.pending || !!fullPreview,
      onClick: () => call('match_full_profiles')
    }, tx('Check profile match', 'Проверить совпадение')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => call('list_profiles')
    }, t("Refresh profiles"))), profileRecovery?.pending && /*#__PURE__*/React.createElement("section", {
      className: cardClass,
      style: {
        borderColor: '#e9b353'
      }
    }, /*#__PURE__*/React.createElement("h2", null, tx('Profile recovery required', 'Требуется восстановление профиля')), /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, profileRecovery.name, " \xB7 ", profileRecovery.phase), /*#__PURE__*/React.createElement("p", {
      className: "text-xs break-all"
    }, profileRecovery.path), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2"
    }, tx('Let go of all keys and close other configurators.', 'Отпустите все клавиши и закройте другие конфигураторы.')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go mt-2',
      disabled: busy,
      onClick: () => call('recover_full_profile', true)
    }, tx('Recover previous profile', 'Восстановить предыдущий профиль'))), profileMatch && /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("p", {
      className: "text-sm"
    }, profileMatch.matching_profiles.length ? tx('Matches: ', 'Совпадение: ') + profileMatch.matching_profiles.join(', ') : profileMatch.full_profile_count ? tx('No match · Unsaved configuration', 'Нет совпадений · несохранённая конфигурация') : tx('No full profiles saved', 'Нет сохранённых полных профилей')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-[var(--text-dim)] mt-1"
    }, tx('Snapshot at time of check; advanced bindings are from the acknowledged local journal.', 'Снимок на момент проверки; расширенные назначения берутся из подтверждённого локального журнала.'))), fullPreview && /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, tx('Apply the profile', 'Применить профиль'), " \xB7 ", fullPreview.name), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2"
    }, fullPreview.unchanged ? tx('The keyboard and Aether are already set like this.', 'Клавиатура и Aether уже настроены так же.') : tx('Nothing is written yet. Below is what will change. Let go of all keys before you press the button.', 'Пока ничего не записано. Ниже видно, что изменится. Перед нажатием кнопки отпустите все клавиши.')), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2 mt-3 mb-4"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: busy || profileRecovery?.pending,
      onClick: () => loaded('apply_full_profile', fullPreview.name, fullPreview.token, true)
    }, tx('Apply profile', 'Применить профиль')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: () => {
        setFullPreview(null);
        setStatus(tx('Cancelled. Nothing is written.', 'Отменено. Ничего не записано.'));
      }
    }, t('Cancel'))), /*#__PURE__*/React.createElement(Boog75ProfileDiff, {
      key: fullPreview.token,
      preview: fullPreview,
      lang: lang,
      keyLabel: keyLabel,
      effects: effects.map(t),
      output: code => fullPreview.key_labels?.[String(code)] || dksOutputs.find(o => o.code === code)?.label || remapOptions.find(o => o.code === code)?.label || keymap.find(o => o.code === code)?.label || `VK ${code}`
    }), /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-[var(--text-dim)] mt-3"
    }, tx('If a write fails, the program puts back what was in the keyboard.', 'Если запись сорвётся, программа вернёт в клавиатуру то, что было.'))), localManage && /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, {
      duplicate: tx('Duplicate', 'Копия'),
      rename: tx('Rename', 'Переименовать'),
      delete: tx('Delete', 'Удалить')
    }[localManage.action], " \xB7 ", localManage.name), localManage.action !== 'delete' && /*#__PURE__*/React.createElement("input", {
      "aria-label": tx('New local profile name', 'Новое имя профиля'),
      className: "block w-full p-2 mt-2",
      maxLength: 60,
      value: newProfileName,
      onChange: e => setNewProfileName(e.target.value)
    }), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: busy || localManage.action !== 'delete' && !newProfileName.trim(),
      onClick: () => call('manage_profile', localManage.action, localManage.name, newProfileName.trim(), true)
    }, tx('Confirm local action', 'Подтвердить действие')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: () => setLocalManage(null)
    }, t('Cancel')))), profileAction === 'full-save' && /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("p", null, tx(`Save full profile “${profileName.trim()}”? Existing profile of this name will be replaced.`, `Сохранить полный профиль «${profileName.trim()}»? Существующий профиль с таким именем будет заменён.`)), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2 mt-2"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: busy,
      onClick: () => loaded('save_full_profile', profileName.trim(), true)
    }, tx('Confirm full save', 'Подтвердить сохранение')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: () => setProfileAction(null)
    }, t('Cancel')))), profileAction && profileAction !== 'full-save' && /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("p", null, lang === 'ru' ? `Записать Press/Release ${profileDetails.find(p => p.name === profileName)?.rgb ? 'и RGB ' : ''}из профиля «${profileName}»? Режимы RT On/Off тоже вернутся. Расширенные клавиши, переназначение и пороги первого нажатия останутся как сейчас: их меняет только полный профиль.` : `Write saved Press/Release ${profileDetails.find(p => p.name === profileName)?.rgb ? "and RGB " : ""}settings from “${profileName}” to the keyboard? RT On/Off modes are also restored. Advanced Keys with their keys, Remap and first press points stay as they are now: only a full profile changes them.`), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2 mt-2"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: busy,
      onClick: () => {
        loaded('load_profile', profileName.trim());
        setProfileAction(null);
      }
    }, t("Confirm"), " ", t(profileAction)), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: () => setProfileAction(null)
    }, t("Cancel")))), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, t("Saved profiles"), " ", /*#__PURE__*/React.createElement("span", {
      className: "font-mono text-sm text-[var(--text-dim)]"
    }, profiles.length)), profiles.length === 0 ? /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2"
    }, t("No local profiles yet.")) : /*#__PURE__*/React.createElement("div", {
      className: "a2-cards two mt-3"
    }, profiles.map(n => {
      const info = profileDetails.find(p => p.name === n);
      return /*#__PURE__*/React.createElement("article", {
        key: n,
        className: 'rounded-xl p-3 bg-[#2a2f33]' + (activeProfile?.name === n ? ' ring-2 ring-[var(--accent)]' : '')
      }, /*#__PURE__*/React.createElement("b", {
        className: "break-all"
      }, n), /*#__PURE__*/React.createElement("p", {
        className: "text-xs text-[var(--text-dim)]"
      }, info?.full ? `${tx('Full profile', 'Полный профиль')} · ${tx('bindings', 'назначений')}: ${info.bindings}${info.off ? ` + ${info.off} ${tx('off', 'выключено')}` : ''}${info.whole ? '' : ' · ' + tx('saved by an older version, without light and points', 'сохранён старой версией, без света и порогов')}` : t(info?.rgb ? "Performance + RGB" : "Performance only")), /*#__PURE__*/React.createElement("div", {
        className: "flex flex-wrap gap-2 mt-2"
      }, /*#__PURE__*/React.createElement("button", {
        className: buttonClass,
        "aria-label": `${t("Load")} ${n}`,
        disabled: busy,
        onClick: () => openProfile(n)
      }, t("Load")), info?.full && bridge('save_full_profile') && /*#__PURE__*/React.createElement("button", {
        className: buttonClass,
        "aria-label": `${tx('Save again', 'Сохранить заново')} ${n}`,
        title: tx('Replace this profile with the settings of now', 'Заменить этот профиль нынешними настройками'),
        disabled: busy || !connected || profileRecovery?.pending,
        onClick: () => {
          setProfileName(n);
          setFullPreview(null);
          setLocalManage(null);
          setProfileAction('full-save');
          page.current?.scrollTo(0, 0);
        }
      }, tx('Save again', 'Сохранить заново')), /*#__PURE__*/React.createElement("button", {
        className: buttonClass,
        "aria-label": `${t("Export")} ${n}`,
        disabled: busy,
        onClick: () => {
          setProfileAction(null);
          setFullPreview(null);
          call('export_profile', n);
        }
      }, t("Export")), bridge('manage_profile') && [['duplicate', tx('Duplicate', 'Копия')], ['rename', tx('Rename', 'Переименовать')], ['delete', tx('Delete', 'Удалить')]].map(([action, name]) => /*#__PURE__*/React.createElement("button", {
        key: action,
        className: buttonClass,
        "aria-label": `${name} ${n}`,
        disabled: busy,
        onClick: () => {
          setLocalManage({
            action,
            name: n
          });
          setNewProfileName(action === 'duplicate' ? n + ' copy' : n);
          setFullPreview(null);
          setProfileAction(null);
          page.current?.scrollTo(0, 0);
        }
      }, name))));
    }))), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, tx('New profile from the keyboard', 'Новый профиль из клавиатуры')), /*#__PURE__*/React.createElement("label", {
      className: "block mt-3 text-sm"
    }, t("Profile name"), /*#__PURE__*/React.createElement("input", {
      className: "block w-full mt-1 p-2",
      "aria-label": t("Profile name"),
      value: profileName,
      maxLength: 60,
      disabled: busy,
      onChange: e => {
        setProfileName(e.target.value);
        setProfileAction(null);
        setFullPreview(null);
      }
    })), /*#__PURE__*/React.createElement("div", {
      className: "mt-3"
    }, bridge('save_full_profile') && /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' go',
      disabled: busy || !connected || !profileName.trim() || profileRecovery?.pending,
      onClick: () => {
        setFullPreview(null);
        setProfileAction('full-save');
        page.current?.scrollTo(0, 0);
      }
    }, tx('Save full profile', 'Сохранить полный профиль')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-[var(--text-dim)] mt-2"
    }, tx('Everything: Press and Release, first press points, Continuous Rapid Trigger, Fine tuning, Remap, Advanced Keys with those that are off, their macros, the light of Aether and of the keyboard.', 'Всё: Press и Release, пороги первого нажатия, Continuous Rapid Trigger, тонкая настройка, переназначение, расширенные клавиши вместе с выключенными, их макросы, свет Aether и свет самой клавиатуры.'))))), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, t("Profile transfer")), /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)] mt-1"
    }, tx('To keep a profile as a file or take it to another PC. “Export” on the card of a profile puts it into the field below, “Download JSON” saves the file.', 'Чтобы сохранить профиль файлом или перенести на другой компьютер. «Экспорт» на карточке профиля кладёт его в поле ниже, «Скачать JSON» сохраняет файл.'), " ", tx('Back again: “Open JSON file”, then “Import locally”. The profile gets into the list, the keyboard does not change.', 'Обратно: «Открыть файл JSON», затем «Импортировать локально». Профиль появится в списке, клавиатура не изменится.')), /*#__PURE__*/React.createElement("textarea", {
      "aria-label": t("Profile JSON"),
      className: "block w-full mt-3 p-2 font-mono text-xs",
      rows: 5,
      maxLength: 8000000,
      value: profileText,
      disabled: busy,
      onChange: e => {
        setProfileText(e.target.value);
        setProfileAction(null);
      }
    }), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2 flex-wrap mt-2"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !profileText.trim(),
      onClick: () => {
        setProfileAction(null);
        call('import_profile', profileText);
      }
    }, t("Import locally")), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => setProfileText('')
    }, t("Clear JSON")), bridge('save_full_profile') && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !profileText.trim(),
      onClick: () => {
        const url = URL.createObjectURL(new Blob([profileText], {
          type: 'application/json'
        }));
        const a = document.createElement('a');
        a.href = url;
        a.download = 'BOOG75-profile.json';
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    }, tx('Download JSON', 'Скачать JSON')), /*#__PURE__*/React.createElement("label", {
      className: buttonClass + ' relative cursor-pointer'
    }, tx('Open JSON file', 'Открыть файл JSON'), /*#__PURE__*/React.createElement("input", {
      type: "file",
      accept: ".json,application/json",
      "aria-label": tx('Open JSON file', 'Открыть файл JSON'),
      className: "absolute inset-0 w-full opacity-0 cursor-pointer",
      disabled: busy,
      onChange: async e => {
        const f = e.target.files?.[0];
        if (!f) return;
        if (f.size > 8000000) {
          setStatus('Profile JSON is too large');
          return;
        }
        try {
          setProfileText(await f.text());
          setFullPreview(null);
          setProfileAction(null);
          setStatus('JSON loaded locally. Review and import.');
        } catch (err) {
          setStatus(String(err));
        } finally {
          e.target.value = '';
        }
      }
    })))))), tab === 'advanced' && /*#__PURE__*/React.createElement("div", {
      className: "a2-head"
    }, /*#__PURE__*/React.createElement("h1", null, t('Advanced Keys')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' ml-auto',
      disabled: busy,
      onClick: () => {
        setSocdReview(null);
        setSocdConsent(false);
        call(managedAvailable ? 'bindings_status' : 'socd_status');
      }
    }, t('Read local status'))), tab === 'advanced' && managedAvailable && /*#__PURE__*/React.createElement(Boog75ManagedPanel, {
      managed: managed,
      targets: dksTargets,
      pairTargets: bindingIndices,
      outputs: dksOutputs,
      layout: layout.length ? layout : window.AetherBoog75PreviewLayout,
      busy: busy,
      connected: connected,
      call: call,
      cardClass: cardClass,
      buttonClass: buttonClass
    }), tab === 'advanced' && (!managedAvailable || managed?.legacy?.length > 0 && !managed.migration_allowed) && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex justify-between flex-wrap gap-2 items-center"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-xl"
    }, t('Current Bindings')), /*#__PURE__*/React.createElement("span", {
      className: "font-mono text-xs opacity-70"
    }, Number(locked) + Number(dksLocked) + Number(extraActive(mt)) + Number(extraActive(toggleStatus)), " / 2 \xB7 ", t('Local operation journal (not hardware state)'))), /*#__PURE__*/React.createElement("div", {
      className: "mt-3 rounded-xl border border-[var(--line)] p-4 flex flex-wrap items-center justify-between gap-3"
    }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("p", {
      className: "font-title text-lg"
    }, locked ? `${socd.mode === 'rs' ? 'Rappy Snappy' : 'SOCD'} · ${pairLabel(localPair)}` : dksLocked ? `DKS · ${keyLabel(dks.target)}` : extraActive(mt) ? `Mod Tap · ${keyLabel(mt.target)}` : extraActive(toggleStatus) ? `Toggle Key · ${keyLabel(toggleStatus.target)}` : t('No active local binding')), /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-sm mt-1"
    }, t(!socd ? 'Read local status first.' : {
      unknown: 'No local record',
      acknowledged: 'Apply acknowledged',
      cleared: 'Removal acknowledged',
      pending: 'Uncertain — apply interrupted',
      clearing: 'Uncertain — removal interrupted'
    }[(locked ? socd : dksLocked ? dks : extraActive(mt) ? mt : extraActive(toggleStatus) ? toggleStatus : socd).state] || 'Read local status first.')), locked && socd.mode !== 'rs' && /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-1"
    }, t(priorities[socd.priority]), " \xB7 ", socd.alternative ? 'ALT ON' : 'ALT OFF')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !connected || !locked || !!socdReview,
      onClick: () => {
        setSocdReview('clear');
        setSocdConsent(false);
      }
    }, t('Review removal'))), dksLocked && extraActive(mt) && /*#__PURE__*/React.createElement("div", {
      className: "mt-2 border rounded-lg p-3 font-mono text-sm"
    }, "Mod Tap \xB7 ", keyLabel(mt.target), " \xB7 slot ", mt.slot, " \xB7 ", mt.state), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-3"
    }, lang === 'ru' ? 'Максимум DKS + Mod Tap; локальные журналы, не чтение слотов.' : 'Maximum DKS + Mod Tap; local journals, not slot readback.')), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-xl"
    }, t('Draft binding')), /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-2 gap-3 mt-3"
    }, [['socd', 'SOCD / Snap Tap', 'Last input wins or choose a fixed priority.'], ['rs', 'Rappy Snappy', 'Deeper pressed key wins.']].map(([m, title, desc]) => /*#__PURE__*/React.createElement("button", {
      key: m,
      "aria-pressed": bindingMode === m,
      disabled: draftDisabled,
      className: buttonClass + ' text-left p-4',
      style: bindingMode === m ? {
        borderColor: 'var(--accent)',
        background: 'color-mix(in srgb,var(--accent) 14%,transparent)'
      } : {},
      onClick: () => setBindingMode(m)
    }, /*#__PURE__*/React.createElement("span", {
      className: "font-title text-lg block"
    }, title), /*#__PURE__*/React.createElement("span", {
      className: "text-xs opacity-75"
    }, t(desc))))), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap items-center justify-between gap-3 mt-5"
    }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("h3", {
      className: "font-title text-lg"
    }, t('Choose two physical keys')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-70"
    }, t('One pair at a time. Protected keys are unavailable.'))), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2"
    }, /*#__PURE__*/React.createElement("button", {
      disabled: draftDisabled,
      className: buttonClass,
      onClick: () => setPair(old => [old[1], old[0]])
    }, t('Swap keys')), /*#__PURE__*/React.createElement("button", {
      disabled: draftDisabled,
      className: buttonClass,
      onClick: () => {
        setPair([46, 48]);
        setPick(0);
      }
    }, t('Reset pair')))), /*#__PURE__*/React.createElement("div", {
      className: "flex justify-center gap-3 items-center my-4"
    }, pair.map((k, n) => /*#__PURE__*/React.createElement(React.Fragment, {
      key: n
    }, n === 1 && /*#__PURE__*/React.createElement("span", {
      className: "text-xl opacity-60"
    }, "\u2194"), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' min-w-24',
      "aria-label": t(n === 0 ? 'Select Key 1' : 'Select Key 2'),
      "aria-pressed": pick === n,
      disabled: draftDisabled,
      style: {
        borderColor: pick === n ? 'var(--accent)' : 'var(--line)',
        background: 'color-mix(in srgb,var(--accent) 12%,transparent)'
      },
      onClick: () => setPick(n)
    }, /*#__PURE__*/React.createElement("span", {
      className: "text-xs opacity-70"
    }, "Key ", n + 1), /*#__PURE__*/React.createElement("span", {
      className: "block font-title text-3xl"
    }, keyLabel(k)))))), /*#__PURE__*/React.createElement("div", {
      className: "max-w-4xl mx-auto"
    }, layout.length ? /*#__PURE__*/React.createElement("div", {
      style: {
        position: 'relative',
        width: '100%',
        aspectRatio: '628 / 267'
      }
    }, layout.map(k => {
      const i = Number(k.index),
        n = pair.indexOf(i),
        allowed = bindingIndices.includes(i);
      return /*#__PURE__*/React.createElement("button", {
        key: i,
        title: keyLabel(i),
        "aria-label": `Physical ${keyLabel(i)}`,
        "aria-pressed": n >= 0,
        disabled: draftDisabled || !allowed,
        onClick: () => selectPairKey(i),
        className: "absolute rounded border text-xs font-mono overflow-hidden disabled:cursor-not-allowed",
        style: {
          left: `${Number(k.x) / 628 * 100}%`,
          top: `${Number(k.y) / 267 * 100}%`,
          width: `${Number(k.width) / 628 * 100}%`,
          height: `${Number(k.height) / 267 * 100}%`,
          borderColor: n >= 0 ? 'var(--accent)' : 'var(--line)',
          background: n >= 0 ? 'var(--accent)' : 'rgba(255,255,255,.045)',
          color: n >= 0 ? 'var(--accent-fg)' : 'var(--text)',
          opacity: allowed ? 1 : .25
        }
      }, keyLabel(i), n >= 0 && /*#__PURE__*/React.createElement("span", {
        className: "block text-[9px]"
      }, n + 1));
    })) : /*#__PURE__*/React.createElement("p", {
      className: "text-sm opacity-70"
    }, t('Connect to display keyboard layout.'))), bindingMode === 'socd' ? /*#__PURE__*/React.createElement("div", {
      className: "rounded-xl border border-[var(--line)] p-4 mt-4"
    }, /*#__PURE__*/React.createElement("h3", {
      className: "font-title"
    }, t('Priority')), /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-2 gap-2 mt-3"
    }, priorities.map((label, i) => /*#__PURE__*/React.createElement("button", {
      key: i,
      disabled: draftDisabled,
      className: buttonClass + ' text-left',
      style: socdPriority === i ? {
        borderColor: 'var(--accent)',
        background: 'color-mix(in srgb,var(--accent) 18%,transparent)'
      } : {},
      onClick: () => setSocdPriority(i),
      "aria-pressed": socdPriority === i
    }, t(label)))), /*#__PURE__*/React.createElement("label", {
      className: "flex gap-2 items-center mt-4 text-sm"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: socdAlt,
      disabled: draftDisabled,
      onChange: e => setSocdAlt(e.target.checked)
    }), t('Alternative Fully Pressed Behaviour')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-75 mt-2"
    }, t('A/D and W/S with Last Input Priority and ALT ON were user-tested; other priorities remain unverified.'))) : /*#__PURE__*/React.createElement("div", {
      className: "rounded-xl border border-[var(--line)] p-4 mt-4"
    }, /*#__PURE__*/React.createElement("h3", {
      className: "font-title"
    }, "Rappy Snappy"), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2"
    }, t('Deeper pressed key wins.')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs opacity-80 mt-2"
    }, t('Rappy Snappy A/D activation and removal were user-tested in 1.3.'))), /*#__PURE__*/React.createElement("p", {
      className: "mt-4 text-sm opacity-80"
    }, t('No hardware slot readback. Do not mix with stock bindings or use in games that prohibit SOCD.')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-3',
      disabled: draftDisabled || !pair.every(i => bindingIndices.includes(i)),
      onClick: () => {
        setSocdReview('apply');
        setSocdConsent(false);
      }
    }, t(bindingMode === 'rs' ? 'Review Rappy Snappy' : 'Review SOCD')), socdReview && /*#__PURE__*/React.createElement("div", {
      className: "mt-4 border rounded-xl border-[var(--accent)] p-4"
    }, /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-sm"
    }, socdReview === 'apply' ? `${bindingMode === 'rs' ? 'Rappy Snappy' : 'SOCD'} · ${pairLabel(pair)}${bindingMode === 'socd' ? ' · ' + t(priorities[socdPriority]) + ' · ' + (socdAlt ? 'ALT ON' : 'ALT OFF') : ''}` : `${socd.mode === 'rs' ? 'Rappy Snappy' : 'SOCD'} · ${pairLabel(localPair)} · ${t('Review removal')}`), /*#__PURE__*/React.createElement("label", {
      className: "flex gap-2 items-start mt-3 text-sm"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: socdConsent,
      onChange: e => setSocdConsent(e.target.checked)
    }), t(socdReview === 'apply' ? 'I checked that the stock configurator has no other advanced bindings and is now closed.' : 'No external binding changes since apply. I understand the scope of the stock clear command is not known.')), /*#__PURE__*/React.createElement("div", {
      className: "flex gap-2 mt-3"
    }, /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy || !connected || !socdConsent,
      onClick: () => {
        socdReview === 'apply' ? call('socd_apply', bindingMode === 'rs' ? 0 : socdPriority, bindingMode === 'rs' ? false : socdAlt, true, pair, bindingMode) : call('socd_clear', true);
        setSocdReview(null);
        setSocdConsent(false);
      }
    }, t(socdReview === 'apply' ? bindingMode === 'rs' ? 'Confirm Rappy Snappy' : 'Confirm SOCD' : 'Confirm removal')), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      onClick: () => {
        setSocdReview(null);
        setSocdConsent(false);
      }
    }, t('Cancel'))))), /*#__PURE__*/React.createElement(Boog75EventTester, {
      key: (locked ? localPair : pair).join(','),
      testKeys: (locked ? localPair : pair).map(i => [layout.find(k => Number(k.index) === i)?.code, keyLabel(i)]).filter(k => k[0]),
      buttonClass: buttonClass,
      cardClass: cardClass
    }), /*#__PURE__*/React.createElement(Boog75DksPanel, {
      dks: dks,
      targets: dksTargets,
      outputs: dksOutputs,
      layout: layout,
      busy: busy,
      connected: connected,
      pairLocked: locked || !socd || !!socdReview,
      extraLocked: extraLocked,
      call: call,
      cardClass: cardClass,
      buttonClass: buttonClass
    }), /*#__PURE__*/React.createElement(Boog75ExtraPanel, {
      mt: mt,
      toggle: toggleStatus,
      dks: dks,
      locked: locked || !socd || !!socdReview,
      targets: dksTargets,
      outputs: dksOutputs,
      layout: layout,
      busy: busy,
      connected: connected,
      call: call,
      cardClass: cardClass,
      buttonClass: buttonClass
    })), tab === 'depth' && /*#__PURE__*/React.createElement(window.AetherBoog75Depth, {
      paused: depthPaused,
      buttonClass: buttonClass,
      cardClass: cardClass,
      lang: lang,
      mark: i => map[i] ? firstPoint(i) : null,
      note: wary ? /*#__PURE__*/React.createElement(Boog75Careful, {
        lang: lang
      }) : null
    }), tab === 'test' && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "a2-head"
    }, /*#__PURE__*/React.createElement("h1", null, tx('Key test', 'Проверка клавиш')), /*#__PURE__*/React.createElement(window.AetherBoog75Tabs, {
      label: tx('Test pages', 'Страницы проверки'),
      value: testPage,
      onChange: setTestPage,
      items: [['all', tx('Whole keyboard', 'Вся клавиатура')], ['wasd', tx('WASD and arrows', 'WASD и стрелки')]]
    })), testPage === 'all' && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement(Boog75FullTester, {
      buttonClass: buttonClass,
      cardClass: cardClass
    }), /*#__PURE__*/React.createElement(window.AetherBoog75Lonely, {
      lang: lang,
      name: keyText,
      buttonClass: buttonClass,
      cardClass: cardClass
    })), testPage === 'wasd' && /*#__PURE__*/React.createElement(Boog75EventTester, {
      buttonClass: buttonClass,
      cardClass: cardClass
    })), tab === 'firmware' && /*#__PURE__*/React.createElement(window.AetherBoog75Firmware, {
      lang,
      busy,
      connected,
      update,
      firmware,
      work,
      compareNow,
      buttonClass,
      cardClass,
      name: keyText,
      status: s => boog75Status(lang, s),
      onCompared: () => setCompareNow(false),
      onRestored: () => call('read'),
      onPrepared: () => {
        autoCancelled.current = true;
      }
    }), tab === 'diagnostics' && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("h1", {
      className: "font-title text-3xl"
    }, t("Advanced diagnostics")), /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)]"
    }, lang === 'ru' ? 'Нужно, только если что-то сломалось: здесь собирают отчёт, по которому ищут причину. В обычной работе открывать не надо.' : 'Only for when something is broken: the reports made here help to find the cause. In everyday use nothing here is needed.')), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("div", {
      className: "flex justify-between items-center gap-2"
    }, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-xl"
    }, t("Trigger modes on your keyboard")), /*#__PURE__*/React.createElement("button", {
      className: buttonClass,
      disabled: busy,
      onClick: () => call('read')
    }, t("Read trigger modes"))), /*#__PURE__*/React.createElement("div", {
      className: "flex flex-wrap gap-3 mt-3"
    }, [...new Set(keys.map(k => k.mode))].sort((a, b) => a - b).map(mode => /*#__PURE__*/React.createElement("div", {
      key: mode,
      className: "rounded-lg border border-[var(--line)] p-3"
    }, /*#__PURE__*/React.createElement("span", {
      className: "font-mono"
    }, "0x", mode.toString(16).padStart(2, '0').toUpperCase()), /*#__PURE__*/React.createElement("div", {
      className: "font-title text-xl"
    }, keys.filter(k => k.mode === mode).length, " ", t("keys"))))), /*#__PURE__*/React.createElement("p", {
      className: "text-sm opacity-70 mt-2"
    }, keys.length ? lang === 'ru' ? `Доступно записей срабатывания: ${keys.length}. ` : `${keys.length} trigger records available. ` : t('Read the trigger table first. '), lang === 'ru' ? '0x01 — фиксированные пороги, 0x02 — динамический Rapid Trigger. Остальные режимы не разрешены для обычной записи.' : '0x01 fixed thresholds; 0x02 dynamic Rapid Trigger. Other modes are not allowed for ordinary editing.')), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-xl"
    }, t("Diagnostic snapshot")), /*#__PURE__*/React.createElement("p", {
      className: "text-sm opacity-75 mt-2"
    }, t("Reads firmware, trigger table, RGB and keymap using verified requests only. No experimental probes or writes. Not a complete backup: advanced slots and calibration are unavailable. Copy the report for troubleshooting; review it before sharing.")), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-3',
      disabled: busy,
      onClick: () => {
        setDiagnosticText('');
        call('diagnostic_snapshot');
      }
    }, t("Collect diagnostic snapshot")), diagnosticText && /*#__PURE__*/React.createElement("textarea", {
      "aria-label": t("Diagnostic JSON"),
      readOnly: true,
      rows: 8,
      className: "block w-full mt-3 rounded bg-black/30 border border-[var(--line)] p-2 font-mono text-xs",
      value: diagnosticText
    })), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", {
      className: "font-title text-xl"
    }, lang === 'ru' ? 'Журнал USB' : 'USB log'), /*#__PURE__*/React.createElement("p", {
      className: "text-sm opacity-75 mt-2"
    }, lang === 'ru' ? 'Что Aether и клавиатура говорили друг другу, когда читались и записывались настройки. Обычных нажатий в нём нет.' : 'What Aether and the keyboard said to each other while settings were read and written. Ordinary typing is not in it.'), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-3',
      disabled: busy,
      onClick: () => call('usb_trace_report')
    }, lang === 'ru' ? 'Экспорт USB-трассировки' : 'Export USB trace'), " ", usbPath && /*#__PURE__*/React.createElement("p", {
      className: "mt-2 text-xs break-all",
      "data-testid": "usb-local-path",
      style: {
        userSelect: 'text'
      }
    }, tx('Local USB log', 'Локальный журнал USB'), " \xB7 ", usbPath), usbText && /*#__PURE__*/React.createElement("textarea", {
      "aria-label": "USB trace JSON",
      readOnly: true,
      rows: 10,
      className: "block w-full mt-3 rounded bg-black/30 border border-[var(--line)] p-2 font-mono text-xs",
      value: usbText
    }))), tab === 'calibration' && /*#__PURE__*/React.createElement(TravelCalibration, {
      lang,
      buttonClass,
      cardClass,
      layout: layout.length ? layout : window.AetherBoog75PreviewLayout
    }), tab === 'interface' && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "a2-head"
    }, /*#__PURE__*/React.createElement("h1", null, tx('Interface', 'Интерфейс'))), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, t('Appearance')), /*#__PURE__*/React.createElement("p", {
      className: "text-sm text-[var(--text-dim)] mt-1"
    }, t('Interface preferences are local; changing them does not write to the keyboard.')), /*#__PURE__*/React.createElement("div", {
      className: "grid grid-cols-1 sm:grid-cols-2 gap-4 mt-4"
    }, /*#__PURE__*/React.createElement("label", null, t('Language'), /*#__PURE__*/React.createElement("select", {
      "aria-label": t('Language'),
      value: lang,
      onChange: e => setLang(e.target.value),
      className: "block w-full p-2 mt-1"
    }, /*#__PURE__*/React.createElement("option", {
      value: "en"
    }, "English"), /*#__PURE__*/React.createElement("option", {
      value: "ru"
    }, "\u0420\u0443\u0441\u0441\u043A\u0438\u0439"))), /*#__PURE__*/React.createElement("label", null, t('Interface scale'), /*#__PURE__*/React.createElement("select", {
      "aria-label": t('Interface scale'),
      value: scale,
      onChange: e => setScale(e.target.value),
      className: "block w-full p-2 mt-1"
    }, /*#__PURE__*/React.createElement("option", {
      value: "85"
    }, "85%"), /*#__PURE__*/React.createElement("option", {
      value: "100"
    }, "100%"), /*#__PURE__*/React.createElement("option", {
      value: "115"
    }, "115%")))), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-4',
      onClick: () => setThemeOpen(true)
    }, t('Open theme editor')))), tab === 'connection' && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "a2-head"
    }, /*#__PURE__*/React.createElement("h1", null, tx('Connection and background', 'Подключение и фон'))), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, t("Connection")), /*#__PURE__*/React.createElement("p", {
      className: "font-mono text-sm mt-2"
    }, t("VID 36B5 · PID 2F8F · vendor interface FF01/0001")), /*#__PURE__*/React.createElement("label", {
      className: "flex gap-2 mt-4 items-center"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: autoConnect,
      disabled: busy,
      onChange: e => {
        autoCancelled.current = true;
        setAutoConnect(e.target.checked);
        try {
          localStorage.setItem('boog75-autoconnect', e.target.checked ? 'on' : 'off');
        } catch {}
      }
    }), " ", t("Auto-connect on next launch")), /*#__PURE__*/React.createElement("button", {
      className: buttonClass + ' mt-3',
      disabled: busy,
      onClick: () => call('diagnostics')
    }, t("Read firmware")), version && /*#__PURE__*/React.createElement("div", {
      className: "flex gap-6 flex-wrap mt-4"
    }, Object.entries(version).map(([k, v]) => /*#__PURE__*/React.createElement("div", {
      key: k
    }, /*#__PURE__*/React.createElement("span", {
      className: "text-xs text-[var(--text-dim)]"
    }, t(k)), /*#__PURE__*/React.createElement("div", {
      className: "font-mono text-lg"
    }, v))))), /*#__PURE__*/React.createElement(window.AetherBoog75Background, {
      buttonClass: buttonClass,
      cardClass: cardClass,
      lang: lang
    })), tab === 'about' && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "a2-head"
    }, /*#__PURE__*/React.createElement("h1", null, t('About'))), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, t('Aether HE — BOOG75 edition'), " \xB7 2.19.4 \xB7 R139 / R140"), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-3"
    }, t('Local profiles and backups are retained when uninstalling.')), /*#__PURE__*/React.createElement("p", {
      className: "text-xs text-[var(--text-dim)] mt-3"
    }, "GPL-3.0 \xB7 Aether HE / MrWhosNexus \xB7 BOOG75 edition \xB7 BOOG75-CHANGELOG.md")), /*#__PURE__*/React.createElement("section", {
      className: cardClass
    }, /*#__PURE__*/React.createElement("h2", null, t("Compatibility")), /*#__PURE__*/React.createElement("p", {
      className: "text-sm mt-2"
    }, t("SOCD, Rappy Snappy and DKS have user-tested cases. Mod Tap and Toggle Key are experimental. With firmware R127 and newer the keyboard calibrates itself. The program does not install firmware."))))))), /*#__PURE__*/React.createElement(ThemePopup, {
      open: themeOpen,
      onClose: () => setThemeOpen(false),
      theme: theme,
      setTheme: setTheme,
      translate: t
    })));
  }

  // Alt or F10 alone opens the menu mode of the window in Windows. The program then gets no calls from the page:
  // depth, status and buttons stand still until the next key or click. Alt with another key works as usual.
  for (const type of ['keydown', 'keyup']) window.addEventListener(type, e => {
    if (e.key === 'Alt' || e.key === 'F10' && !e.shiftKey && !e.ctrlKey && !e.altKey) e.preventDefault();
  }, true);
  // A click leaves the control under the mouse focused, and the next key would go to it: S picks another base in a list, Space clicks
  // the button again, Home moves a slider to its end. Here people press keys to try the keyboard (owner, 26.12.2026). So after a click only
  // fields for typing take keys, and a slider takes arrows while the mouse is over it. An open list hears keys by itself, the page is not told.
  // After Tab everything works from the keyboard as usual. Space never scrolls the page.
  let byMouse = false;
  const STRAY = ['Enter', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Home', 'End', 'PageUp', 'PageDown'];
  window.addEventListener('pointerdown', () => {
    byMouse = true;
  }, true);
  window.addEventListener('keydown', e => {
    if (e.key === 'Tab') {
      byMouse = false;
      return;
    }
    const el = document.activeElement,
      page = !el || el === document.body || el === document.documentElement;
    if (e.ctrlKey || e.altKey || e.metaKey || !(e.key.length === 1 || STRAY.includes(e.key))) return;
    if (page) {
      if (e.key === ' ') e.preventDefault();
      return;
    }
    if (!byMouse || !el.matches('button,select,summary,a[href],label,input[type=range],input[type=checkbox],input[type=radio],input[type=color],input[type=file]')) return;
    if (e.key.length === 1 && e.key !== ' ' && el.tagName !== 'SELECT') return; // only a list listens to letters
    if (el.type === 'range' && e.key.startsWith('Arrow') && el.matches(':hover')) return;
    e.preventDefault();
  }, true);
  ReactDOM.createRoot(document.getElementById("root")).render(location.hash === "#boog75-preview" ? /*#__PURE__*/React.createElement(Boog75Preview, null) : /*#__PURE__*/React.createElement(App, null));
})();