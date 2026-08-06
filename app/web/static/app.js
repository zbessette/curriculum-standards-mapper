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

// Upload drop zone: accept dragged files and show what's selected, so the user
// gets feedback before submitting rather than staring at an unlabelled control.
(() => {
  const zone = document.getElementById("dropzone");
  const input = document.getElementById("fileinput");
  const chosen = document.getElementById("chosen");
  if (!zone || !input || !chosen) return;

  const describe = () => {
    const files = Array.from(input.files || []);
    if (!files.length) { chosen.textContent = ""; return; }
    chosen.textContent = files.length === 1
      ? files[0].name
      : `${files.length} files selected: ` + files.map((f) => f.name).join(", ");
  };

  input.addEventListener("change", describe);

  ["dragenter", "dragover"].forEach((evt) =>
    zone.addEventListener(evt, (e) => {
      e.preventDefault();
      zone.classList.add("over");
    })
  );
  ["dragleave", "drop"].forEach((evt) =>
    zone.addEventListener(evt, (e) => {
      e.preventDefault();
      zone.classList.remove("over");
    })
  );
  zone.addEventListener("drop", (e) => {
    if (!e.dataTransfer || !e.dataTransfer.files.length) return;
    input.files = e.dataTransfer.files;
    describe();
  });
})();
