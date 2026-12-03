"use strict";

// A short text message in the top-right corner (just under the header) that goes
// away by itself. It is a popover so it also shows above open popups.
const toast = (() => {
  const box = document.createElement("div");
  box.className = "toast-msg";
  box.setAttribute("role", "alert");
  const canPop = "showPopover" in HTMLElement.prototype;
  if (canPop) box.setAttribute("popover", "manual");
  let hideTimer;
  let removeTimer;
  // Just under the header, or at the top of what is visible if the page has scrolled.
  const place = () => {
    const header = document.querySelector(".app-header")?.getBoundingClientRect().bottom || 0;
    const visibleTop = window.visualViewport?.offsetTop || 0;
    box.style.setProperty("--toast-top", `${Math.round(Math.max(header, visibleTop) + 8)}px`);
  };
  return (message) => {
    if (!message) return;
    if (!box.isConnected) document.body.append(box);
    clearTimeout(hideTimer);
    clearTimeout(removeTimer);
    box.textContent = message;
    if (canPop) {
      if (box.matches(":popover-open")) box.hidePopover();
      box.showPopover(); // shown last, so it sits above everything
    }
    place();
    box.classList.remove("show");
    void box.offsetWidth; // restart the fade-in
    box.classList.add("show");
    hideTimer = setTimeout(() => {
      box.classList.remove("show");
      removeTimer = setTimeout(() => canPop && box.hidePopover(), 250);
    }, 3500);
  };
})();

// Close button on the error under the log in / sign up title.
document.addEventListener("click", (event) => {
  event.target.closest("[data-dismiss-error]")?.closest(".auth-error")?.remove();
});

// Account forms: a form-level error (for example "Wrong email or password.")
// shows as a toast. Errors about one field stay under that field.
// The text stays in the page for screen readers.
document.querySelectorAll("form[data-toast-errors]").forEach((form) => {
  const notes = form.querySelectorAll(".alert-danger");
  notes.forEach((note) => note.classList.add("visually-hidden"));
  if (notes.length) toast(notes[0].textContent.trim());
});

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

// Field checks on the account forms (log in, sign up, reset password).
// Each problem shows under its own field; the server checks everything again
// (including common passwords).
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// Show (or clear, with "") one short message under a field.
const setFieldError = (input, message) => {
  const box = input.closest(".mb-3") || input.parentElement;
  box.querySelectorAll(".invalid-feedback:not([data-live])").forEach((old) => old.remove());
  let note = box.querySelector("[data-live]");
  if (!note) {
    note = document.createElement("div");
    note.className = "invalid-feedback";
    note.id = `${input.id}_error`;
    note.dataset.live = "";
    note.setAttribute("aria-live", "polite");
    box.append(note);
  }
  note.textContent = message;
  note.hidden = !message;
  note.classList.toggle("d-block", Boolean(message));
  if (message) {
    input.setAttribute("aria-invalid", "true");
    input.setAttribute("aria-describedby", note.id);
  } else {
    input.removeAttribute("aria-invalid");
    if (input.getAttribute("aria-describedby") === note.id) input.removeAttribute("aria-describedby");
  }
};

document.querySelectorAll("form[data-validate]").forEach((form) => {
  const field = (...names) => names.map((name) => form.elements[name]).find(Boolean);
  const email = field("email", "username"); // the login form calls the email "username"
  const loginPassword = field("password");
  const password = field("password1", "new_password1");
  const confirm = field("password2", "new_password2");

  // Each rule returns a message, or "" when the field is fine.
  // "final" is false while typing, so half-typed values are not judged too early.
  const rules = new Map();
  if (email) {
    rules.set(email, () => {
      const value = email.value.trim();
      if (!value) return "Enter your email.";
      return EMAIL_PATTERN.test(value) ? "" : "Enter a valid email.";
    });
  }
  if (loginPassword) rules.set(loginPassword, () => (loginPassword.value ? "" : "Enter your password."));
  if (password) {
    rules.set(password, () => {
      const value = password.value;
      const name = (email?.value.split("@")[0] || "").toLowerCase();
      if (!value) return "Enter a password.";
      if (value.length < 10) return `Use at least 10 characters (${value.length}/10).`;
      if (/^\d+$/.test(value)) return "Don't use only numbers.";
      if (name.length >= 4 && value.toLowerCase().includes(name)) return "Too similar to your email.";
      return "";
    });
  }
  if (confirm) {
    rules.set(confirm, (final = true) => {
      const value = confirm.value;
      if (!value) return "Enter the password again.";
      if (!password || value === password.value) return "";
      // Say nothing while what is typed so far still matches.
      return !final && password.value.startsWith(value) ? "" : "Passwords don't match.";
    });
  }

  const check = (input, final = true) => {
    const message = rules.get(input)(final);
    setFieldError(input, message);
    return !message;
  };
  const marked = (input) => input.getAttribute("aria-invalid") === "true";

  rules.forEach((_, input) => {
    // Judge a field once they move on (an empty field is only judged on submit).
    input.addEventListener("blur", () => input.value && check(input));
    input.addEventListener("input", () => {
      if (input === password && input.value) {
        check(password); // live count while choosing a new password
        if (confirm?.value) check(confirm, false);
      } else if (input === confirm && input.value) {
        check(confirm, false);
      } else if (marked(input)) {
        check(input, false); // clear the message as soon as it is fixed
      }
    });
  });

  // On submit: check every field; stop and go to the first problem.
  // Runs before other submit handlers (capture), so nothing else reacts to a bad form.
  form.addEventListener("submit", (event) => {
    let first = null;
    rules.forEach((_, input) => {
      if (!check(input) && !first) first = input;
    });
    if (first) {
      event.preventDefault();
      event.stopImmediatePropagation();
      first.focus();
    }
  }, true);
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
  form.addEventListener("submit", (event) => {
    if (event.defaultPrevented) return;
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
  const steps = resetDialog.querySelectorAll("[data-reset-step]");
  const sentEmail = resetDialog.querySelector("[data-reset-sent-email]");
  const sentTitle = resetDialog.querySelector("[data-reset-sent-title]");
  const loginEmail = document.querySelector('.auth-form input[name="username"]');
  let sending = false;

  const showStep = (name) => steps.forEach((step) => { step.hidden = step.dataset.resetStep !== name; });

  const clearErrors = () => setFieldError(email, "");

  const fieldError = (message) => {
    setFieldError(email, message);
    email.focus();
  };

  const formError = (message) => toast(message);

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
    const value = email.value.trim(); // already checked by the field checks above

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
        formError(data.error || "Something went wrong. Try again.");
      }
    } catch {
      formError("No connection. Try again.");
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
