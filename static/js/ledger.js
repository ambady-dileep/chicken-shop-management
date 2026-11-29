"use strict";

// Picking a date shows the sales straight away, so the button is only
// needed when JavaScript is off.
// The To calendar never offers a day before From.
document.querySelectorAll("[data-autofilter]").forEach((form) => {
  const from = form.querySelector('[name="from_date"]');
  const to = form.querySelector('[name="to_date"]');
  const limitTo = () => {
    to.min = from.value || "2000-01-01";
  };

  form.querySelector("[data-filter-submit]").hidden = true;
  form.addEventListener("change", (event) => {
    // Moving From past To starts a new range instead of showing an error.
    if (event.target === from && to.value && from.value && to.value < from.value) to.value = "";
    limitTo();
    form.requestSubmit();
  });
  limitTo();
});

// Tapping a ledger row opens the sale in a pop-up with Edit and Delete.
// Without JavaScript, the date link still opens the sale's own page.
const dialog = document.querySelector("[data-sale-dialog]");

if (dialog) {
  const deleteForm = dialog.querySelector("[data-delete-confirm]");
  const fields = ["date", "time", "weight", "price", "total"];

  const open = (row) => {
    fields.forEach((name) => {
      dialog.querySelector(`[data-field="${name}"]`).textContent = row.dataset[name];
    });
    dialog.querySelector("[data-edit]").href = row.dataset.editUrl;
    deleteForm.action = row.dataset.deleteUrl;
    deleteForm.hidden = true;
    dialog.showModal();
  };

  document.querySelectorAll("tr[data-sale]").forEach((row) => {
    row.addEventListener("click", (event) => {
      event.preventDefault(); // the date link opens the pop-up instead
      open(row);
    });
  });

  dialog.addEventListener("click", (event) => {
    if (event.target === dialog || event.target.closest("[data-close]")) {
      dialog.close(); // back button, or a tap outside the pop-up
    } else if (event.target.closest("[data-ask-delete]")) {
      deleteForm.hidden = false;
      deleteForm.querySelector('button[type="submit"]').focus();
    } else if (event.target.closest("[data-cancel-delete]")) {
      deleteForm.hidden = true;
    }
  });
}
