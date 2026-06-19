// Keyboard shortcuts for the review screen.
// a = accept, r = reject the first pending card; j/k = next/prev standard.
document.addEventListener("keydown", (e) => {
  if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;
  const key = e.key.toLowerCase();
  if (key === "a" || key === "r") {
    const sel = key === "a" ? ".card .btn.accept" : ".card .btn.reject";
    const btn = document.querySelector("#evidence " + sel);
    if (btn) { btn.click(); e.preventDefault(); }
  } else if (key === "j" || key === "k") {
    const rows = Array.from(document.querySelectorAll(".srow"));
    const i = rows.findIndex((r) => r.classList.contains("active"));
    const next = rows[key === "j" ? i + 1 : i - 1];
    if (next) { next.click(); e.preventDefault(); }
  }
});
