// A cut number is the link between the drawing and the table. Clicking either
// side highlights every element carrying that number.
(() => {
  if (location.pathname === "/cart") {
    const banner = document.getElementById("cart-banner");
    if (banner) banner.hidden = true;
  }

  const menuToggle = document.getElementById("menu-toggle");
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("nav-backdrop");
  if (menuToggle && sidebar && backdrop) {
    const isMobile = () => window.matchMedia("(max-width: 720px)").matches;
    const setNav = (open) => {
      const show = open && isMobile();
      sidebar.classList.toggle("open", show);
      sidebar.setAttribute("aria-hidden", String(!show));
      backdrop.hidden = !show;
      menuToggle.setAttribute("aria-expanded", String(show));
    };
    menuToggle.addEventListener("click", () => setNav(!sidebar.classList.contains("open")));
    document.getElementById("nav-close").addEventListener("click", () => setNav(false));
    backdrop.addEventListener("click", () => setNav(false));
    sidebar.querySelectorAll("a").forEach((a) => a.addEventListener("click", () => setNav(false)));
    document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") setNav(false); });
    window.addEventListener("resize", () => { if (!isMobile()) setNav(false); });
  }

  window.initCartSteppers = (scope = document, keepZero = false) => {
    scope.querySelectorAll(".cart-cell").forEach((cell) => {
      const input = cell.querySelector("input");
      const minus = cell.querySelector(".cart-minus");
      const plus = cell.querySelector(".cart-plus");
      const available = Number(cell.dataset.available);

      function paint(q) {
        input.value = q;
        minus.classList.toggle("off", q <= 0);
        plus.classList.toggle("off", q >= available);
      }
      async function set(q) {
        const params = {qty: String(q)};
        if (keepZero) params.keep_zero = "1";
        const res = await fetch("/cart/set/" + encodeURIComponent(cell.dataset.cartId),
          {method: "POST", body: new URLSearchParams(params)});
        if (!res.ok) return;
        const j = await res.json();
        paint(j.item);
        window.updateCartBanner(j.total);
      }
      minus.addEventListener("click", () => set(Number(input.value) - 1));
      plus.addEventListener("click", () => set(Number(input.value) + 1));
      input.addEventListener("change", () => set(Number(input.value)));
      paint(Number(input.value));
    });

    scope.querySelectorAll(".cart-remove").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const res = await fetch("/cart/remove/" + encodeURIComponent(btn.dataset.remove),
          {method: "POST", body: new URLSearchParams({ajax: "1"})});
        if (!res.ok) return;
        const j = await res.json();
        window.updateCartBanner(j.total);
        btn.closest("tr").remove();
      });
    });
  };

  window.updateCartBanner = (n) => {
    const banner = document.getElementById("cart-banner");
    if (banner) banner.hidden = !n;
    const count = document.getElementById("cart-banner-count");
    if (count) count.textContent = n;
  };

  const nodes = () => Array.from(document.querySelectorAll(
    ".cut[data-cut], .cut-name[data-cut], .leader[data-cut], .leader-text[data-cut], "
    + ".box[data-cut], .box-text[data-cut], .region[data-cut], .band[data-cut], "
    + ".tagbox[data-cut], .part[data-cut], .part-label[data-cut], tr[data-cut]"));

  function select(n, on) {
    nodes().forEach((el) => {
      if (el.dataset.cut === String(n)) el.classList.toggle("active", on);
    });
  }

  document.querySelectorAll("[data-confirm]").forEach((el) => {
    const ask = (ev) => { if (!confirm(el.dataset.confirm)) ev.preventDefault(); };
    if (el.tagName === "FORM") el.addEventListener("submit", ask);
    else el.addEventListener("click", ask);
  });

  // Tab into a field (or click it) and the whole value is selected, ready to replace.
  document.addEventListener("focusin", (ev) => {
    const el = ev.target;
    if (el.matches && el.matches("table.cuts input, table.cuts textarea") && el.select) {
      el.select();
    }
  });

  document.addEventListener("click", (ev) => {
    const region = ev.target.closest(".cut, .cut-name, .leader, .leader-text, .box, .box-text, "
      + ".region, .band, .tagbox, .part, .part-label");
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
