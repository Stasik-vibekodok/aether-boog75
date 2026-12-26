/* The soft lights behind the window drift ten steps a second, and stand still while another window is in front.
   Left to the browser they moved with every picture of the screen, up to 240 times a second: that was nearly all the work of the open window
   (evidence/2026-12-26-scripts/draw_cost.py). The path is the animation «drift» in head_inner.html, which is paused there. */
(() => {
  const STEP = 100;
  setInterval(() => {
    if (document.hidden || !(window.aetherInFront ?? document.hasFocus())) return; // hasFocus() is always true inside the program, boog75_sight.py tells instead
    for (const light of document.querySelectorAll('.aurora-blob')) for (const path of light.getAnimations()) path.currentTime += STEP;
  }, STEP);
})();