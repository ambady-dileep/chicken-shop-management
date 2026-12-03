"use strict";

// Add an eye button inside every password field to show or hide it.
// The icon sprite's address is taken from an icon already on the page.
const sprite = (document.querySelector("svg.icon use")?.getAttribute("href") || "").split("#")[0];
document.querySelectorAll('input[type="password"]').forEach((input) => {
  const group = document.createElement("div");
  group.className = "pw-field";
  input.replaceWith(group);

  const button = document.createElement("button");
  button.type = "button";
  button.className = "pw-toggle";
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  svg.append(use);
  button.append(svg);

  const update = () => {
    const hidden = input.type === "password";
    use.setAttribute("href", `${sprite}#${hidden ? "eye" : "eye-slash"}`);
    button.setAttribute("aria-label", hidden ? "Show password" : "Hide password");
    button.setAttribute("aria-pressed", String(!hidden));
  };
  button.addEventListener("click", () => {
    input.type = input.type === "password" ? "text" : "password";
    update();
  });
  update();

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
// While a popup is open (for example "Forgot password?"), the page behind it is
// left exactly as it is: typing happens in the popup, not on the page.
const viewport = window.visualViewport;
if (viewport && document.body.classList.contains("fit") && !document.querySelector("[data-kb-fit]")) {
  const root = document.documentElement;
  const popupOpen = () => document.querySelector("dialog[open]") !== null;
  const reveal = () => {
    if (popupOpen()) return;
    if (document.activeElement?.matches("input, textarea")) {
      document.activeElement.scrollIntoView({ block: "nearest", behavior: "instant" });
    }
  };
  const update = () => {
    // Popups stay inside the part of the screen the keyboard does not cover.
    const top = Math.max(0, viewport.offsetTop);
    root.style.setProperty("--vv-top", `${Math.round(top)}px`);
    root.style.setProperty("--vv-bottom", `${Math.round(Math.max(0, window.innerHeight - top - viewport.height))}px`);
    const covered = popupOpen() ? 0 : window.innerHeight - viewport.height;
    root.style.setProperty("--kb", covered > 120 ? `${Math.round(covered)}px` : "0px");
    if (covered > 120) requestAnimationFrame(reveal);
  };
  viewport.addEventListener("resize", update);
  viewport.addEventListener("scroll", update);
  // A popup closed while the keyboard is still open: make room on the page again.
  document.addEventListener("close", update, true);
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
// Forms sent without leaving the page (data-no-lock) manage their own button.
document.querySelectorAll('form[method="post"]:not([data-no-lock])').forEach((form) => {
  form.addEventListener("submit", () => {
    form.querySelectorAll('button[type="submit"]').forEach((button) => {
      button.disabled = true;
    });
  });
});

window.addEventListener("pageshow", () => {
  document.querySelectorAll('form[method="post"]:not([data-no-lock]) button[type="submit"]').forEach((button) => {
    button.disabled = false;
  });
});

// "Forgot password?" on the login page opens a window instead of a new page.
// The server sends the same answer for every email, so this never shows
// whether an account exists.
const resetDialog = document.querySelector("[data-reset-dialog]");
if (resetDialog) {
  const form = resetDialog.querySelector("[data-reset-form]");
  const email = form.elements.email;
  const submit = form.querySelector("[data-reset-submit]");
  const alertBox = form.querySelector("[data-reset-error]");
  const steps = resetDialog.querySelectorAll("[data-reset-step]");
  const sentEmail = resetDialog.querySelector("[data-reset-sent-email]");
  const sentTitle = resetDialog.querySelector("[data-reset-sent-title]");
  const loginEmail = document.querySelector('.auth-form input[name="username"]');
  let sending = false;

  const showStep = (name) => steps.forEach((step) => { step.hidden = step.dataset.resetStep !== name; });

  const clearErrors = () => {
    alertBox.hidden = true;
    email.removeAttribute("aria-invalid");
    email.removeAttribute("aria-describedby");
    form.querySelectorAll(".invalid-feedback").forEach((note) => note.remove());
  };

  const fieldError = (message) => {
    const note = document.createElement("div");
    note.className = "invalid-feedback d-block";
    note.id = `${email.id}_error`;
    note.textContent = message;
    email.after(note);
    email.setAttribute("aria-invalid", "true");
    email.setAttribute("aria-describedby", note.id);
    email.focus();
  };

  const formError = (message) => {
    alertBox.querySelector("span").textContent = message;
    alertBox.hidden = false;
  };

  document.querySelectorAll("[data-open-reset]").forEach((link) => {
    link.addEventListener("click", (event) => {
      event.preventDefault();
      clearErrors();
      showStep("ask");
      // Start with the email already typed in the login form.
      if (loginEmail && loginEmail.value.trim()) email.value = loginEmail.value.trim();
      resetDialog.showModal();
    });
  });

  resetDialog.addEventListener("click", (event) => {
    if (event.target === resetDialog || event.target.closest("[data-close]")) resetDialog.close();
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (sending) return;
    clearErrors();
    const value = email.value.trim();
    if (!value) {
      fieldError("Enter your email address.");
      return;
    }

    sending = true;
    submit.disabled = true;
    submit.textContent = "Sending…";
    try {
      const response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      });
      const data = await response.json().catch(() => ({}));
      if (response.ok) {
        sentEmail.textContent = value;
        showStep("sent");
        sentTitle.focus();
      } else if (data.errors && data.errors.email) {
        fieldError(data.errors.email[0]);
      } else {
        formError(data.error || "Something went wrong. Please try again.");
      }
    } catch {
      formError("Could not connect. Check your internet and try again.");
    } finally {
      sending = false;
      submit.disabled = false;
      submit.textContent = "Send link";
    }
  });
}

// Log in and sign up: while typing, tapping a link must not close the keyboard
// first. That would move the link (see "Forgot password?") under the finger.
document.querySelectorAll(".auth-form").forEach((box) => {
  box.addEventListener("mousedown", (event) => {
    if (event.target.closest("a")) event.preventDefault();
  });
});
