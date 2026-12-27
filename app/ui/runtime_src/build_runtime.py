#!/usr/bin/env python3
"""Build the offline BOOG75 UI from checked-in sources with Python and Node.js.

Run from the repository root: python app/ui/runtime_src/build_runtime.py
"""
import base64
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
UI = os.path.dirname(HERE)
OUT = os.path.join(UI, "index_runtime.html")
BUILD = os.path.join(HERE, "build")

FONT_FILES = {
    "instrument-serif-400": "fonts/instrument-serif-400.woff2",
    "schibsted-grotesk-400": "fonts/schibsted-grotesk-400.woff2",
    "schibsted-grotesk-500": "fonts/schibsted-grotesk-500.woff2",
    "schibsted-grotesk-600": "fonts/schibsted-grotesk-600.woff2",
    "fragment-mono-400": "fonts/fragment-mono-400.woff2",
    "fragment-mono-400i": "fonts/fragment-mono-400i.woff2",
}


def embed_local_fonts(head):
    """Replace url("<local-font-key>") placeholders with data: URIs read
    directly from ui/runtime_src/fonts/ — no manifest/UUID, no network."""
    def repl(m):
        key = m.group(1)
        path = FONT_FILES.get(key)
        if not path:
            raise ValueError(f"Unknown local font: {key}")
        raw = open(os.path.join(HERE, path), "rb").read()
        b64 = base64.b64encode(raw).decode("ascii")
        return f'url("data:font/woff2;base64,{b64}")'
    return re.sub(
        r'url\(["\']?(instrument-serif-[\w-]+|schibsted-grotesk-[\w-]+|fragment-mono-[\w-]+)["\']?\)',
        repl, head)


def compile_jsx():
    os.makedirs(BUILD, exist_ok=True)
    babel = os.path.join(HERE, "vendor", "babel.js")
    # Dependency order matters: desktop.jsx + workspace files must come BEFORE
    # app.jsx so app.jsx can read window.AetherDesktop / window.AetherWorkspaces.
    # Workspace files (workspaces/*.jsx) are auto-discovered so later waves
    # can drop in keymap.jsx / lighting.jsx / etc. without editing this list.
    ws_dir = os.path.join(HERE, "workspaces")
    ws_jobs = []
    if os.path.isdir(ws_dir):
        for fn in sorted(os.listdir(ws_dir)):
            if fn.endswith(".jsx"):
                stem = os.path.splitext(fn)[0]
                ws_jobs.append((f"workspaces/{fn}", f"ws_{stem}.js"))
    # Shared UI components (src/components/*.jsx) are auto-discovered the same
    # way — compiled before app.jsx so it can read their window.* exports.
    comp_dir = os.path.join(HERE, "src", "components")
    comp_jobs = []
    if os.path.isdir(comp_dir):
        for fn in sorted(os.listdir(comp_dir)):
            if fn.endswith(".jsx"):
                stem = os.path.splitext(fn)[0]
                comp_jobs.append((f"src/components/{fn}", f"comp_{stem}.js"))
    jobs = [
        ("vendor/icons.jsx", "icons.js"),
        ("src/keyboard.jsx", "keyboard.js"),
        ("src/sections.jsx", "sections.js"),
        ("vendor/theme.jsx", "theme.js"),
        ("src/desktop.jsx", "desktop.js"),
        *ws_jobs,
        *comp_jobs,
        ("src/board-submit.jsx", "board-submit.js"),
        ("src/wizard.jsx", "wizard.js"),
        ("src/app.jsx", "app.js"),
    ]
    pairs = [[os.path.join(HERE, i), os.path.join(BUILD, o)] for i, o in jobs]
    print("Compiling JSX with bundled Babel...")
    subprocess.run(
        ["node", os.path.join(HERE, "compile.cjs"), babel, json.dumps(pairs)],
        check=True,
    )
    return [o for _, o in jobs]


def main():
    with open(os.path.join(HERE, "head_inner.html"), encoding="utf-8") as stream:
        head = embed_local_fonts(stream.read())

    compiled = compile_jsx()

    def vendor(name):
        return open(os.path.join(HERE, "vendor", name), encoding="utf-8", errors="replace").read()

    def built(name):
        return open(os.path.join(BUILD, name), encoding="utf-8").read()

    # Dependency order: React, ReactDOM, Tailwind, then the compiled design
    # modules (in the exact order compile_jsx built them — desktop + workspaces
    # land before app), then App is already last in that list.
    scripts = [
        ("react", vendor("react.js")),
        ("react-dom", vendor("react-dom.js")),
        ("tailwind", vendor("tailwind.js")),
        ("boog75-preview-layout", "window.AetherBoog75PreviewLayout = " + json.dumps(json.load(open(os.path.join(UI, "layouts", "boog75.json"), encoding="utf-8"))["keys"], ensure_ascii=True) + ";"),
    ]
    for out in compiled:
        scripts.append((os.path.splitext(out)[0], built(out)))
    # Capture any runtime JS error before the modules run, so app_web.py's
    # render-state probe can report it (window.__aetherErrors).
    err_collector = (
        '<script>window.__aetherErrors=[];'
        "window.addEventListener('error',e=>window.__aetherErrors.push(String((e&&e.message)||(e&&e.error)||e)));"
        "window.addEventListener('unhandledrejection',e=>window.__aetherErrors.push('promise: '+String(e&&e.reason)));"
        "</script>"
    )
    script_html = err_collector + "\n" + "\n".join(
        f'<script data-mod="{name}">\n{code}\n</script>' for name, code in scripts
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
{head}
</head>
<body class="min-h-screen" style="overflow: hidden;">
<div class="bg-layer" aria-hidden="true">
  <div class="aurora-blob" style="background: radial-gradient(circle, var(--accent), transparent 70%); top: -10%; left: -5%;"></div>
  <div class="aurora-blob b2" style="background: radial-gradient(circle, var(--accent-2), transparent 70%); top: 20%; right: -10%;"></div>
  <div class="aurora-blob b3" style="background: radial-gradient(circle, var(--accent-3, var(--accent)), transparent 70%); bottom: -15%; left: 20%;"></div>
  <div class="grain"></div>
  <div class="vignette"></div>
</div>
<div id="__bg-image-layer"></div>
<div id="root" class="relative z-10"></div>
{script_html}
</body>
</html>
"""
    # Offline assertion: no live network references for fonts/assets. Scoped to
    # actual resource-loading contexts (href=/src=/url(...) and the Google Fonts
    # domains) rather than any bare "http(s)://" substring — react.js/react-dom.js/
    # tailwind.js vendor bundles legitimately contain https://reactjs.org,
    # https://github.com, etc. inside warning-message strings and comments; those
    # are static text, never fetched, and predate this task.
    banned = set(re.findall(r'(fonts\.googleapis\.com|fonts\.gstatic\.com)', html))
    banned |= set(re.findall(r'(?:href|src)=["\']https?://[^"\']*', html))
    banned |= set(re.findall(r'url\(\s*["\']?https?://[^)"\']*', html))
    if banned:
        raise SystemExit(f"Offline check failed: network references present: {banned}")

    with open(OUT, "w", encoding="utf-8") as stream:
        stream.write(html)
    kb = len(html) / 1024
    print(f"\nWrote {OUT}  ({kb:.0f} KB)")


if __name__ == "__main__":
    main()
