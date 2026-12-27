"use strict";
// Sorting and replay only. No network requests, no storage.

const table = document.getElementById("leaderboard");
if (table) {
  const heads = [...table.tHead.rows[0].cells];
  heads.forEach((head, column) => {
    head.querySelector("button").addEventListener("click", () => {
      const ascending = head.getAttribute("aria-sort") !== "ascending";
      heads.forEach((other) => other.removeAttribute("aria-sort"));
      head.setAttribute("aria-sort", ascending ? "ascending" : "descending");
      const value = (row) => row.cells[column].dataset.value;
      const rows = [...table.tBodies[0].rows].sort((a, b) => {
        const x = value(a), y = value(b);
        if (x === "" || y === "") return (x === "") - (y === ""); // unmeasured goes last
        const order = x.localeCompare(y, "en", { numeric: true });
        return ascending ? order : -order;
      });
      table.tBodies[0].append(...rows);
    });
  });
}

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
