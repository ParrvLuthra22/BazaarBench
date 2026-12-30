"use strict";
// Replay controls only. No network requests, no storage.

const replay = document.getElementById("replay");
if (replay) {
  const steps = [...replay.querySelectorAll(".step")];
  const controls = replay.querySelector(".controls");
  const status = controls.querySelector("[role=status]");
  let current = 0;
  const show = (all) => {
    steps.forEach((step, index) => { step.hidden = !all && index !== current; });
    status.textContent = all ? `All ${steps.length} steps` : `Step ${current + 1} of ${steps.length}`;
  };
  controls.addEventListener("click", (event) => {
    const move = event.target.dataset.move;
    if (!move) return;
    if (move === "all") return show(true);
    current = Math.min(Math.max(current + Number(move), 0), steps.length - 1);
    show(false);
  });
  controls.hidden = false;
  show(false);
}
