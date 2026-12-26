/* Theme customizer popup — palette (1-4 colors) + image backdrop */
(() => {
  const {
    useState,
    useEffect,
    useRef
  } = React;
  const {
    IDownload,
    ICheck,
    ITrash,
    IPlus,
    IRefresh
  } = window.AetherIcons;

  /* ===== Curated palettes (each up to 4 colors) ===== */
  const PALETTE_PRESETS = [{
    name: "Lagoon",
    colors: ["#6fe8c0"]
  }, {
    name: "Ember",
    colors: ["#f4b268"]
  }, {
    name: "Tide",
    colors: ["#6fe8c0", "#8ae0ff"]
  }, {
    name: "Moss",
    colors: ["#7be3b0", "#c9e07a"]
  }, {
    name: "Aurora",
    colors: ["#6fe8c0", "#f4b268"]
  }, {
    name: "Mono Slate",
    colors: ["#94a3b8"]
  }];

  // Ready pictures: a dark ground with two large soft lights. `was` tells the same picture of 2.5.3 and older, which was nearly black.
  const lights = (ground, first, second) => "data:image/svg+xml;utf8," + encodeURIComponent(`<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 800 500' preserveAspectRatio='none'><defs><radialGradient id='a' cx='25%' cy='20%' r='70%'><stop offset='0' stop-color='${first}' stop-opacity='0.9'/><stop offset='1' stop-color='${first}' stop-opacity='0'/></radialGradient><radialGradient id='b' cx='85%' cy='90%' r='75%'><stop offset='0' stop-color='${second}' stop-opacity='0.9'/><stop offset='1' stop-color='${second}' stop-opacity='0'/></radialGradient></defs><rect width='800' height='500' fill='${ground}'/><rect width='800' height='500' fill='url(#a)'/><rect width='800' height='500' fill='url(#b)'/></svg>`);
  const IMAGE_PRESETS = [{
    name: "Ember",
    url: lights("#1c0d08", "#f08a35", "#1f8f7c"),
    was: "0c1a17"
  }, {
    name: "Tide",
    url: lights("#06182e", "#2fb4dc", "#2456c8"),
    was: "08131f"
  }, {
    name: "Moss",
    url: lights("#0b1f14", "#9ccb45", "#1f8a5a"),
    was: "0b1510"
  }, {
    name: "Violet Hour",
    url: lights("#170b33", "#8a5cf6", "#e0588c"),
    was: "150f1d"
  }];

  /* ===== Helpers ===== */
  function hexToRgb(hex) {
    const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
    return m ? {
      r: parseInt(m[1], 16),
      g: parseInt(m[2], 16),
      b: parseInt(m[3], 16)
    } : null;
  }
  function isLight(hex) {
    const r = hexToRgb(hex);
    if (!r) return false;
    const L = 0.299 * r.r + 0.587 * r.g + 0.114 * r.b;
    return L > 160;
  }
  function glowFor(hex, alpha = 0.45) {
    const r = hexToRgb(hex);
    if (!r) return "rgba(255,255,255,0.3)";
    return `rgba(${r.r},${r.g},${r.b},${alpha})`;
  }
  const DEFAULT_THEME = {
    palette: ["#6fe8c0"],
    // 1-4 colors
    gradientAngle: 135,
    useImage: false,
    image: null,
    imageOpacity: 0.6
  };
  function applyTheme(theme) {
    const root = document.documentElement;
    const colors = theme.palette && theme.palette.length ? theme.palette : ["#6fe8c0"];
    const c1 = colors[0];
    root.style.setProperty("--accent", c1);
    root.style.setProperty("--accent-2", colors[1] || c1);
    root.style.setProperty("--accent-3", colors[2] || c1);
    root.style.setProperty("--accent-4", colors[3] || c1);
    root.style.setProperty("--accent-glow", glowFor(c1, 0.45));
    root.style.setProperty("--accent-fg", isLight(c1) ? "#0b0f19" : "#ffffff");
    const gradient = colors.length > 1 ? `linear-gradient(${theme.gradientAngle ?? 135}deg, ${colors.join(", ")})` : c1;
    root.style.setProperty("--accent-gradient", gradient);
    if (colors.length > 1) document.body.classList.add("accent-is-gradient");else document.body.classList.remove("accent-is-gradient");
    const bg = document.getElementById("__bg-image-layer");
    if (theme.useImage && theme.image && bg) {
      bg.style.backgroundImage = `url("${theme.image}")`;
      bg.style.opacity = theme.imageOpacity ?? 0.6;
      bg.style.display = "block";
    } else if (bg) {
      bg.style.display = "none";
    }
    document.body.classList.toggle("has-picture", !!(theme.useImage && theme.image && bg)); // the window lets the picture through
  }

  /* Migrate older themes (single accent / gradient mode) to palette */
  function migrate(t) {
    const ready = typeof t.image === "string" && t.image.startsWith("data:image/svg+xml") && IMAGE_PRESETS.find(p => t.image.includes(p.was));
    if (ready) t = {
      ...t,
      image: ready.url
    };
    if (Array.isArray(t.palette)) return t;
    // Legacy structure
    const palette = [];
    if (t.mode === "gradient" && t.gradient) {
      palette.push(t.gradient.from, t.gradient.to);
    } else if (t.accent) {
      palette.push(t.accent);
    } else {
      palette.push("#6fe8c0");
    }
    return {
      palette,
      gradientAngle: t.gradient?.angle ?? 135,
      useImage: t.mode === "image",
      image: t.image || null,
      imageOpacity: t.imageOpacity ?? 0.35
    };
  }

  /* ===== Public hook ===== */
  function useTheme() {
    const [theme, setThemeState] = useState(() => {
      try {
        const raw = JSON.parse(localStorage.getItem("aether-theme"));
        if (!raw) return DEFAULT_THEME;
        return {
          ...DEFAULT_THEME,
          ...migrate(raw)
        };
      } catch {
        return DEFAULT_THEME;
      }
    });
    useEffect(() => {
      applyTheme(theme);
      try {
        localStorage.setItem("aether-theme", JSON.stringify(theme));
      } catch {}
    }, [theme]);
    return [theme, setThemeState];
  }

  /* ===== Multi-color slot ===== */
  const ColorSlot = ({
    color,
    onChange,
    onRemove,
    removable,
    translate = s => s
  }) => /*#__PURE__*/React.createElement("div", {
    className: "a2-theme-slot",
    style: {
      background: color,
      color: isLight(color) ? "#14201a" : "#fff"
    }
  }, /*#__PURE__*/React.createElement("input", {
    type: "color",
    value: color,
    "aria-label": color.toUpperCase(),
    onChange: e => onChange(e.target.value)
  }), /*#__PURE__*/React.createElement("span", null, color.toUpperCase()), removable && /*#__PURE__*/React.createElement("button", {
    type: "button",
    onClick: onRemove,
    title: translate("Remove"),
    "aria-label": translate("Remove")
  }, "\u2715"));
  const AddSlot = ({
    onAdd,
    translate = s => s
  }) => /*#__PURE__*/React.createElement("button", {
    type: "button",
    onClick: onAdd,
    className: "a2-theme-slot add"
  }, /*#__PURE__*/React.createElement(IPlus, {
    size: 14
  }), " ", translate("Add"));

  /* ===== Popup ===== */
  const ThemePopup = ({
    open,
    onClose,
    theme,
    setTheme,
    translate = s => s
  }) => {
    const [tab, setTab] = useState("palette");
    const [draft, setDraft] = useState(theme);
    const fileRef = useRef(null);
    useEffect(() => {
      if (open) {
        setDraft(theme);
        setTab("palette");
      }
    }, [open]);
    useEffect(() => {
      if (open) applyTheme(draft);
    }, [draft, open]);
    useEffect(() => {
      const onKey = e => {
        if (e.key === "Escape" && open) handleClose();
      };
      window.addEventListener("keydown", onKey);
      return () => window.removeEventListener("keydown", onKey);
    }, [open]);
    const handleClose = () => {
      applyTheme(theme);
      onClose();
    };
    const handleApply = () => {
      setTheme(draft);
      onClose();
    };
    const handleReset = () => {
      setDraft(DEFAULT_THEME);
    };
    const palette = draft.palette || ["#6fe8c0"];
    const setSlot = (i, value) => {
      const p = [...palette];
      p[i] = value;
      setDraft(d => ({
        ...d,
        palette: p
      }));
    };
    const addSlot = () => {
      if (palette.length >= 4) return;
      const next = ["#f4b268", "#8ae0ff", "#c9e07a"][palette.length - 1] || "#ffffff";
      setDraft(d => ({
        ...d,
        palette: [...palette, next]
      }));
    };
    const removeSlot = i => {
      if (palette.length <= 1) return;
      setDraft(d => ({
        ...d,
        palette: palette.filter((_, idx) => idx !== i)
      }));
    };
    const usePreset = colors => setDraft(d => ({
      ...d,
      palette: [...colors]
    }));
    const onImageFile = file => {
      if (!file) return;
      const reader = new FileReader();
      reader.onload = e => {
        // A photo of a phone takes more room than the browser keeps between starts. No screen needs more than this.
        const photo = new Image();
        photo.onload = () => {
          const share = Math.min(1, 1920 / Math.max(photo.width, photo.height)),
            sheet = document.createElement("canvas");
          sheet.width = Math.max(1, Math.round(photo.width * share));
          sheet.height = Math.max(1, Math.round(photo.height * share));
          sheet.getContext("2d").drawImage(photo, 0, 0, sheet.width, sheet.height);
          setDraft(d => ({
            ...d,
            image: sheet.toDataURL("image/jpeg", 0.85),
            useImage: true
          }));
        };
        photo.src = e.target.result;
      };
      reader.readAsDataURL(file);
    };
    if (!open) return null;

    // The look of the rest of the window: one font, its cards, tabs and buttons (class a2-theme in head_inner.html).
    return /*#__PURE__*/React.createElement("div", {
      className: "a2-theme" + (tab === "image" ? " see" : "")
    }, /*#__PURE__*/React.createElement("div", {
      role: "dialog",
      "aria-modal": "true",
      "aria-label": translate("Customize Theme"),
      className: "a2-theme-box"
    }, /*#__PURE__*/React.createElement("div", {
      className: "a2-theme-head"
    }, /*#__PURE__*/React.createElement("div", null, /*#__PURE__*/React.createElement("h2", null, translate("Customize Theme")), /*#__PURE__*/React.createElement("p", null, translate("Pick up to 4 colors \u2014 they'll cascade through the app, accents and lighting."))), /*#__PURE__*/React.createElement("button", {
      type: "button",
      onClick: handleClose,
      "aria-label": translate("Close"),
      className: "a2-btn"
    }, "\u2715")), /*#__PURE__*/React.createElement("div", {
      className: "a2-tabs"
    }, [["palette", "Palette"], ["image", "Background"]].map(([id, label]) => /*#__PURE__*/React.createElement("button", {
      key: id,
      type: "button",
      "aria-pressed": tab === id,
      className: tab === id ? "on" : "",
      onClick: () => setTab(id)
    }, translate(label)))), /*#__PURE__*/React.createElement("div", {
      className: "a2-theme-body"
    }, tab === "palette" && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("div", {
      className: "a2-theme-slots"
    }, palette.map((c, i) => /*#__PURE__*/React.createElement(ColorSlot, {
      key: i,
      color: c,
      onChange: v => setSlot(i, v),
      onRemove: () => removeSlot(i),
      removable: palette.length > 1,
      translate: translate
    })), palette.length < 4 && /*#__PURE__*/React.createElement(AddSlot, {
      onAdd: addSlot,
      translate: translate
    })), /*#__PURE__*/React.createElement("div", {
      className: "a2-theme-band",
      style: {
        background: palette.length > 1 ? `linear-gradient(${draft.gradientAngle ?? 135}deg, ${palette.join(", ")})` : palette[0],
        color: palette.every(isLight) ? "#14201a" : "#fff"
      }
    }, palette.length === 1 ? translate("Solid") : `${translate("Gradient")} · ${palette.length} ${translate("stops")}`), palette.length > 1 && /*#__PURE__*/React.createElement("label", {
      className: "a2-theme-line"
    }, /*#__PURE__*/React.createElement("span", null, translate("Gradient angle"), /*#__PURE__*/React.createElement("b", null, draft.gradientAngle ?? 135, "\xB0")), /*#__PURE__*/React.createElement("input", {
      type: "range",
      min: 0,
      max: 360,
      step: 1,
      value: draft.gradientAngle ?? 135,
      onChange: e => setDraft(d => ({
        ...d,
        gradientAngle: parseInt(e.target.value)
      }))
    })), /*#__PURE__*/React.createElement("h3", null, translate("Presets")), /*#__PURE__*/React.createElement("div", {
      className: "a2-theme-grid"
    }, PALETTE_PRESETS.map((p, i) => {
      const isSel = JSON.stringify(palette) === JSON.stringify(p.colors);
      return /*#__PURE__*/React.createElement("button", {
        key: i,
        type: "button",
        "aria-pressed": isSel,
        onClick: () => usePreset(p.colors),
        className: isSel ? "on" : ""
      }, /*#__PURE__*/React.createElement("i", null, p.colors.map((c, j) => /*#__PURE__*/React.createElement("u", {
        key: j,
        style: {
          background: c
        }
      }))), /*#__PURE__*/React.createElement("span", null, p.name, isSel && /*#__PURE__*/React.createElement(ICheck, {
        size: 12
      })));
    }))), tab === "image" && /*#__PURE__*/React.createElement(React.Fragment, null, /*#__PURE__*/React.createElement("label", {
      className: "a2-theme-check"
    }, /*#__PURE__*/React.createElement("input", {
      type: "checkbox",
      checked: !!draft.useImage,
      onChange: e => {
        const on = e.target.checked;
        setDraft(d => ({
          ...d,
          useImage: on
        }));
      }
    }), translate("Use background image")), /*#__PURE__*/React.createElement("div", {
      className: "a2-theme-grid"
    }, IMAGE_PRESETS.map(p => {
      const active = draft.image === p.url;
      return /*#__PURE__*/React.createElement("button", {
        key: p.name,
        type: "button",
        "aria-pressed": active,
        onClick: () => setDraft(d => ({
          ...d,
          image: p.url,
          useImage: true
        })),
        className: active ? "on" : ""
      }, /*#__PURE__*/React.createElement("i", {
        className: "picture",
        style: {
          background: `url("${p.url}") center/cover`
        }
      }), /*#__PURE__*/React.createElement("span", null, p.name, active && /*#__PURE__*/React.createElement(ICheck, {
        size: 12
      })));
    })), /*#__PURE__*/React.createElement("h3", null, translate("Upload custom image")), /*#__PURE__*/React.createElement("div", {
      className: "a2-theme-file"
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      onClick: () => fileRef.current?.click(),
      className: "a2-btn"
    }, /*#__PURE__*/React.createElement(IDownload, {
      size: 14
    }), " ", translate("Choose image")), draft.image && /*#__PURE__*/React.createElement("button", {
      type: "button",
      onClick: () => setDraft(d => ({
        ...d,
        image: null
      })),
      className: "a2-btn"
    }, /*#__PURE__*/React.createElement(ITrash, {
      size: 14
    }), " ", translate("Remove")), /*#__PURE__*/React.createElement("input", {
      ref: fileRef,
      type: "file",
      accept: "image/*",
      className: "hidden",
      onChange: e => onImageFile(e.target.files?.[0])
    })), draft.image && draft.useImage && /*#__PURE__*/React.createElement("label", {
      className: "a2-theme-line"
    }, /*#__PURE__*/React.createElement("span", null, translate("Opacity"), /*#__PURE__*/React.createElement("b", null, Math.round((draft.imageOpacity ?? 0.35) * 100), "%")), /*#__PURE__*/React.createElement("input", {
      type: "range",
      min: 5,
      max: 100,
      step: 1,
      value: Math.round((draft.imageOpacity ?? 0.35) * 100),
      onChange: e => setDraft(d => ({
        ...d,
        imageOpacity: parseInt(e.target.value) / 100
      }))
    })))), /*#__PURE__*/React.createElement("div", {
      className: "a2-theme-foot"
    }, /*#__PURE__*/React.createElement("button", {
      type: "button",
      onClick: handleReset,
      className: "a2-btn"
    }, /*#__PURE__*/React.createElement(IRefresh, {
      size: 14
    }), " ", translate("Reset")), /*#__PURE__*/React.createElement("button", {
      type: "button",
      onClick: handleClose,
      className: "a2-btn"
    }, translate("Cancel")), /*#__PURE__*/React.createElement("button", {
      type: "button",
      onClick: handleApply,
      className: "a2-btn go"
    }, translate("Apply")))));
  };

  /* ===== Reusable multi-color picker (1-4 colors) for other settings ===== */
  const ColorPalettePicker = ({
    colors,
    onChange,
    max = 4,
    label
  }) => {
    const setSlot = (i, value) => {
      const p = [...colors];
      p[i] = value;
      onChange(p);
    };
    const add = () => {
      if (colors.length >= max) return;
      const seeds = ["#6fe8c0", "#f4b268", "#8ae0ff", "#c9e07a"];
      onChange([...colors, seeds[colors.length] || "#ffffff"]);
    };
    const remove = i => {
      if (colors.length <= 1) return;
      onChange(colors.filter((_, idx) => idx !== i));
    };
    return /*#__PURE__*/React.createElement("div", null, label && /*#__PURE__*/React.createElement("div", {
      className: "font-display text-[11px] uppercase tracking-[0.22em] text-slate-400 mb-2"
    }, label), /*#__PURE__*/React.createElement("div", {
      className: "flex items-stretch gap-2"
    }, colors.map((c, i) => /*#__PURE__*/React.createElement("div", {
      key: i,
      className: "relative w-12 h-12"
    }, /*#__PURE__*/React.createElement("div", {
      className: "relative w-full h-full rounded-xl overflow-hidden ring-1 ring-white/10",
      style: {
        background: c,
        boxShadow: `0 0 12px ${c}55`
      }
    }, /*#__PURE__*/React.createElement("input", {
      type: "color",
      value: c,
      onChange: e => setSlot(i, e.target.value),
      className: "absolute inset-0 opacity-0 cursor-pointer w-full h-full"
    })), colors.length > 1 && /*#__PURE__*/React.createElement("button", {
      onClick: () => remove(i),
      title: "Remove",
      className: "absolute -top-1.5 -right-1.5 w-4 h-4 rounded-full bg-slate-900 ring-1 ring-white/20 text-slate-300 hover:text-rose-300 grid place-items-center text-[9px]"
    }, "\u2715"))), colors.length < max && /*#__PURE__*/React.createElement("button", {
      onClick: add,
      className: "w-12 h-12 rounded-xl border-2 border-dashed border-white/15 bg-white/[0.02] text-slate-400 hover:border-white/30 hover:bg-white/[0.04] hover:text-white grid place-items-center transition-all"
    }, /*#__PURE__*/React.createElement(IPlus, {
      size: 14
    }))));
  };
  window.AetherTheme = {
    ThemePopup,
    useTheme,
    applyTheme,
    DEFAULT_THEME,
    ColorPalettePicker
  };
})();