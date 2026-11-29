"use strict";

// Live preview only. The server calculates the total that is saved.
// Whole-number maths (grams × paise) avoids floating-point rounding errors.

function toUnits(text, decimals) {
  const match = /^(\d*)\.?(\d*)$/.exec(text.trim());
  if (!match || (!match[1] && !match[2]) || match[2].length > decimals) return null;
  return BigInt((match[1] || "0") + match[2].padEnd(decimals, "0"));
}

function fromUnits(units, decimals) {
  const digits = units.toString().padStart(decimals + 1, "0");
  return `${digits.slice(0, -decimals)}.${digits.slice(-decimals)}`;
}

// Indian grouping: "12543000" -> "1,25,43,000"
function groupIndian(text) {
  const [whole, fraction] = text.split(".");
  const head = whole.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",");
  const grouped = head ? `${head},${whole.slice(-3)}` : whole;
  return fraction === undefined ? grouped : `${grouped}.${fraction}`;
}

function totalInPaise(grams, paise) {
  return (grams * paise + 500n) / 1000n; // half a paisa rounds up, as on the server
}

document.querySelectorAll("[data-sale-preview]").forEach((preview) => {
  const form = preview.closest("form");
  const weightInput = form.querySelector('[name="weight_kg"]');
  const priceInput = form.querySelector('[name="price_per_kg"], [name="shown_price"]');
  const quickWeights = form.querySelectorAll("[data-quick-weight]");
  const show = (name, text) => {
    preview.querySelector(`[data-${name}]`).textContent = text;
  };

  const update = () => {
    const grams = toUnits(weightInput.value, 3);
    const paise = toUnits(priceInput.value, 2);
    show("weight", grams === null ? "—" : fromUnits(grams, 3));
    show("price", paise === null ? "—" : groupIndian(fromUnits(paise, 2)));
    show(
      "total",
      grams === null || paise === null ? "—" : groupIndian(fromUnits(totalInPaise(grams, paise), 2))
    );
    quickWeights.forEach((button) => {
      button.setAttribute("aria-pressed", String(toUnits(button.value, 3) === grams));
    });
  };

  quickWeights.forEach((button) => {
    button.addEventListener("click", () => {
      weightInput.value = button.value;
      update();
    });
  });

  form.addEventListener("input", update);
  window.addEventListener("pageshow", update);
  update();
});

// Tapping a weight button or Save must not close the phone keyboard first,
// which would move the page under the finger.
document.querySelectorAll("[data-sale-form]").forEach((form) => {
  form.addEventListener("mousedown", (event) => {
    if (event.target.closest("button")) event.preventDefault();
  });
});

// New sale on a phone: while the keyboard is open, show a compact page that
// fits exactly between the top of the screen and the keyboard, with no scrolling.
document.querySelectorAll("[data-kb-fit]").forEach((form) => {
  const root = document.documentElement;
  const phone = window.matchMedia("(max-width: 47.99rem)");
  const viewport = window.visualViewport;

  const sync = () => {
    const active = document.activeElement;
    const typing = phone.matches && form.contains(active) && active.matches("input:not([type=hidden])");
    root.classList.toggle("kb-open", typing);
    if (!typing) {
      root.classList.remove("kb-locked");
      return;
    }
    const height = Math.round(viewport ? viewport.height : window.innerHeight);
    root.style.setProperty("--vvh", `${height}px`);
    window.scrollTo(0, 0);
    // Lock scrolling only when everything really fits, so Save is never cut off.
    requestAnimationFrame(() => {
      root.classList.toggle("kb-locked", document.body.scrollHeight <= height + 1);
      window.scrollTo(0, 0);
    });
  };

  form.addEventListener("focusin", sync);
  form.addEventListener("focusout", () => setTimeout(sync, 50));
  viewport?.addEventListener("resize", sync);
  viewport?.addEventListener("scroll", () => {
    if (root.classList.contains("kb-locked")) window.scrollTo(0, 0);
  });

  // On computers, start with the weight box ready.
  if (window.matchMedia("(pointer: fine)").matches && !phone.matches) {
    form.querySelector('[name="weight_kg"]').focus();
  }
});
