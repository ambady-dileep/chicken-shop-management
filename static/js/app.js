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

// Messages close on tap, or by themselves after a few seconds.
document.querySelectorAll("[data-flash]").forEach((flash) => {
  const close = () => {
    flash.style.opacity = "0";
    setTimeout(() => flash.remove(), 200);
  };
  flash.querySelector("button").addEventListener("click", close);
  setTimeout(close, 6000);
});

// Log out asks first. Without JavaScript the button logs out straight away.
const logoutForm = document.querySelector("[data-confirm-logout]");
const logoutDialog = document.querySelector("[data-logout-dialog]");
if (logoutForm && logoutDialog?.showModal) {
  logoutForm.addEventListener("submit", (event) => {
    event.preventDefault();
    logoutDialog.showModal();
  });
  logoutDialog.addEventListener("click", (event) => {
    if (event.target === logoutDialog || event.target.closest("[data-close]")) {
      logoutDialog.close(); // Cancel, or a tap outside
    } else if (event.target.closest("[data-confirm]")) {
      event.target.closest("[data-confirm]").disabled = true;
      logoutForm.submit();
    }
  });
}

// Stop double submits. Re-enable when the page is restored with the Back button.
document.querySelectorAll('form[method="post"]').forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (event.defaultPrevented) return; // e.g. waiting for the log out confirmation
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
