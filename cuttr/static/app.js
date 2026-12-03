// A cut number is the link between the drawing and the table. Clicking either
// side highlights every element carrying that number.
(() => {
  const nodes = () => Array.from(document.querySelectorAll(
    ".cut[data-cut], .cut-name[data-cut], .leader[data-cut], .leader-text[data-cut], "
    + ".box[data-cut], .box-text[data-cut], .region[data-cut], .band[data-cut], "
    + ".tagbox[data-cut], tr[data-cut]"));

  function select(n, on) {
    nodes().forEach((el) => {
      if (el.dataset.cut === String(n)) el.classList.toggle("active", on);
    });
  }

  document.addEventListener("click", (ev) => {
    const region = ev.target.closest(".cut, .cut-name, .leader, .leader-text, .box, .box-text, "
      + ".region, .band, .tagbox");
    if (region) {
      const n = region.dataset.cut;
      select(n, !region.classList.contains("active"));
      return;
    }
    const row = ev.target.closest("tr[data-cut]");
    if (row && !ev.target.closest("input, textarea, select, button, a")) {
      const n = row.dataset.cut;
      select(n, !row.classList.contains("active"));
    }
  });
})();
