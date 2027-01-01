/* ==========================================================================
   Toasts, modal dialogs & form wiring
   ========================================================================== */

import { escapeHtml, qs, qsa } from "./utils.js";

export function toast(message, type = "success") {
  const root = qs("#toast-root");
  if (!root) return;
  while (root.children.length >= 4) root.firstElementChild.remove();
  const icon = type === "error" ? "!" : type === "info" ? "i" : "✓";
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.setAttribute("role", type === "error" ? "alert" : "status");
  el.innerHTML = `<span class="toast-icon" aria-hidden="true">${icon}</span><span>${escapeHtml(message)}</span>`;
  root.appendChild(el);
  setTimeout(
    () => {
      el.classList.add("toast-out");
      setTimeout(() => el.remove(), 260);
    },
    type === "error" ? 5600 : 3800,
  );
}

let activeModal = null;

export function getActiveModal() {
  return activeModal;
}

export function openModal({ title, subtitle = "", body = "", size = "md" }) {
  closeModal();
  const root = qs("#modal-root");
  root.innerHTML = `
    <div class="modal-backdrop" data-modal-backdrop>
      <div class="modal modal-${size}" role="dialog" aria-modal="true" aria-labelledby="modal-title">
        <header class="modal-head">
          <div>
            <h2 id="modal-title">${escapeHtml(title)}</h2>
            ${subtitle ? `<p class="modal-sub">${escapeHtml(subtitle)}</p>` : ""}
          </div>
          <button class="icon-btn" type="button" data-modal-close aria-label="Close dialog">✕</button>
        </header>
        <div class="modal-body">${body}</div>
      </div>
    </div>`;
  const backdrop = qs("[data-modal-backdrop]", root);
  backdrop.addEventListener("mousedown", (event) => {
    if (event.target === backdrop) closeModal();
  });
  qsa("[data-modal-close]", root).forEach((button) => button.addEventListener("click", closeModal));
  activeModal = qs(".modal", root);
  document.body.classList.add("modal-open");
  const focusTarget = qs(
    ".modal-body input:not([type=hidden]):not([disabled]), .modal-body select, .modal-body textarea",
    activeModal,
  );
  (focusTarget || qs("[data-modal-close]", activeModal)).focus();
  return activeModal;
}

export function closeModal() {
  const root = qs("#modal-root");
  if (!root || !root.innerHTML) return;
  root.innerHTML = "";
  document.body.classList.remove("modal-open");
  activeModal = null;
}

/** Confirmation dialog. `onConfirm` should call closeModal() on success; any
 *  error it throws is shown inline so the user can read the reason and cancel. */
export function confirmDialog({ title, message, confirmLabel = "Delete", onConfirm }) {
  const modal = openModal({
    title,
    size: "sm",
    body: `
      <p class="confirm-text">${message}</p>
      <div class="form-error" data-confirm-error hidden style="margin-top: 0.85rem"></div>
      <div class="modal-actions">
        <button class="btn btn-ghost" type="button" data-modal-close>Cancel</button>
        <button class="btn btn-danger" type="button" data-confirm>${escapeHtml(confirmLabel)}</button>
      </div>`,
  });
  const confirmBtn = qs("[data-confirm]", modal);
  const errorBox = qs("[data-confirm-error]", modal);
  confirmBtn.addEventListener("click", async () => {
    errorBox.hidden = true;
    const originalLabel = confirmBtn.textContent;
    confirmBtn.disabled = true;
    confirmBtn.textContent = "Working…";
    try {
      await onConfirm();
    } catch (error) {
      if (error && error.sessionHandled) return;
      errorBox.textContent = (error && error.message) || "Something went wrong.";
      errorBox.hidden = false;
      confirmBtn.disabled = false;
      confirmBtn.textContent = originalLabel;
    }
  });
}

/** Wire a modal form: native validity check + inline server error display. */
export function wireForm(modal, formSelector, errorSelector, handler) {
  const form = qs(formSelector, modal);
  if (!form) return;
  const errorBox = qs(errorSelector, modal);
  const submitBtn = qs('button[type="submit"]', form);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (errorBox) errorBox.hidden = true;
    if (!form.reportValidity()) return;
    const originalLabel = submitBtn.textContent;
    submitBtn.disabled = true;
    submitBtn.textContent = "Saving…";
    try {
      await handler();
    } catch (error) {
      if (error && error.sessionHandled) return;
      const message = (error && error.message) || "Something went wrong.";
      if (errorBox) {
        errorBox.textContent = message;
        errorBox.hidden = false;
      } else {
        toast(message, "error");
      }
      submitBtn.disabled = false;
      submitBtn.textContent = originalLabel;
    }
  });
}
