"use strict";

// Add a Show/Hide button to every password field.
document.querySelectorAll('input[type="password"]').forEach((input) => {
  const group = document.createElement("div");
  group.className = "input-group";
  input.replaceWith(group);

  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn btn-plain";
  button.textContent = "Show";
  button.setAttribute("aria-label", "Show password");
  button.addEventListener("click", () => {
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.textContent = show ? "Hide" : "Show";
    button.setAttribute("aria-label", show ? "Hide password" : "Show password");
  });

  group.append(input, button);
});

// New passwords are checked while typing, one short message under the field.
// The server still checks everything again (including common passwords).
document.querySelectorAll("form[data-live-check]").forEach((form) => {
  const email = form.querySelector('[name="email"]');
  const password = form.querySelector('[name="password1"], [name="new_password1"]');
  const confirm = form.querySelector('[name="password2"], [name="new_password2"]');

  const show = (input, message) => {
    const box = input.closest(".mb-3");
    box.querySelectorAll(".invalid-feedback:not([data-live])").forEach((old) => old.remove());
    let note = box.querySelector("[data-live]");
    if (!note) {
      note = document.createElement("div");
      note.className = "invalid-feedback d-block";
      note.dataset.live = "";
      note.setAttribute("aria-live", "polite");
      box.append(note);
    }
    note.textContent = message;
    note.hidden = !message;
    input.setAttribute("aria-invalid", String(Boolean(message)));
  };

  const passwordProblem = (value) => {
    const name = (email?.value.split("@")[0] || "").toLowerCase();
    if (!value) return "";
    if (value.length < 10) return `Use at least 10 characters (${value.length}/10).`;
    if (/^\d+$/.test(value)) return "Don't use only numbers.";
    if (name.length >= 4 && value.toLowerCase().includes(name)) return "Don't use your email in the password.";
    return "";
  };
  const confirmProblem = (finished) => {
    const value = confirm.value;
    if (!value || value === password.value) return "";
    // Say nothing while what is typed so far still matches.
    return !finished && password.value.startsWith(value) ? "" : "Passwords don't match.";
  };
  const emailProblem = () =>
    !email.value || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.value.trim()) ? "" : "Enter a valid email address.";

  password.addEventListener("input", () => {
    show(password, passwordProblem(password.value));
    if (confirm.value) show(confirm, confirmProblem(false));
  });
  confirm.addEventListener("input", () => show(confirm, confirmProblem(false)));
  confirm.addEventListener("blur", () => confirm.value && show(confirm, confirmProblem(true)));
  if (email) {
    // Only judge the email once they move on; after that, update as they fix it.
    email.addEventListener("blur", () => email.value && show(email, emailProblem()));
    email.addEventListener("input", () => {
      if (email.getAttribute("aria-invalid") === "true") show(email, emailProblem());
    });
  }
});

// Screen-sized pages scroll only while the phone keyboard covers part of them,
// so the next field can be reached. (New sale has its own keyboard layout.)
const viewport = window.visualViewport;
if (viewport && document.body.classList.contains("fit") && !document.querySelector("[data-kb-fit]")) {
  const reveal = () => {
    if (document.activeElement?.matches("input, textarea")) {
      document.activeElement.scrollIntoView({ block: "nearest", behavior: "instant" });
    }
  };
  viewport.addEventListener("resize", () => {
    const covered = window.innerHeight - viewport.height;
    document.documentElement.style.setProperty("--kb", covered > 120 ? `${Math.round(covered)}px` : "0px");
    if (covered > 120) requestAnimationFrame(reveal);
  });
  document.addEventListener("focusin", () => setTimeout(reveal, 300));
}

// Messages close on tap, or by themselves after a few seconds.
document.querySelectorAll("[data-flash]").forEach((flash) => {
  const close = () => {
    flash.style.opacity = "0";
    setTimeout(() => flash.remove(), 200);
  };
  flash.querySelector("button").addEventListener("click", close);
  setTimeout(close, 6000);
});

// Stop double submits. Re-enable when the page is restored with the Back button.
document.querySelectorAll('form[method="post"]').forEach((form) => {
  form.addEventListener("submit", () => {
    form.querySelectorAll('button[type="submit"]').forEach((button) => {
      button.disabled = true;
    });
  });
});

window.addEventListener("pageshow", () => {
  document.querySelectorAll('form[method="post"] button[type="submit"]').forEach((button) => {
    button.disabled = false;
  });
});
