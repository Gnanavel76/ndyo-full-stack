/* ==========================================================================
   DOM, escaping, role and formatting helpers
   ========================================================================== */

import { state } from "./config.js";

export const qs = (selector, root = document) => root.querySelector(selector);
export const qsa = (selector, root = document) => Array.from(root.querySelectorAll(selector));

export function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => {
    switch (ch) {
      case "&":
        return "&amp;";
      case "<":
        return "&lt;";
      case ">":
        return "&gt;";
      case '"':
        return "&quot;";
      default:
        return "&#39;";
    }
  });
}

export function isInstructor() {
  return state.user?.role === "instructor";
}

export function scopedStudentId() {
  return !isInstructor() && state.user?.student_id ? Number(state.user.student_id) : null;
}

export function initialsOf(name) {
  const parts = String(name || "?")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2);
  return parts.map((part) => part[0].toUpperCase()).join("") || "?";
}

export function formatPercent(rate) {
  if (rate === null || rate === undefined) return "—";
  return `${Math.round(rate * 100)}%`;
}

export function rateTone(rate) {
  if (rate === null || rate === undefined) return "none";
  if (rate >= 0.85) return "good";
  if (rate >= 0.7) return "warn";
  return "bad";
}

/** Small percentage + horizontal bar widget used in tables and modals. */
export function rateBlock(rate) {
  if (rate === null || rate === undefined) {
    return '<span class="rate"><span class="rate-value none">No records</span></span>';
  }
  const width = Math.max(0, Math.min(100, Math.round(rate * 100)));
  const tone = rateTone(rate);
  return `<div class="rate" title="${width}% attendance"><span class="rate-value ${tone}">${width}%</span><span class="bar"><span class="bar-fill ${tone}" style="width:${width}%"></span></span></div>`;
}

export function statusBadge(status) {
  return status === "present"
    ? '<span class="badge badge-present">Present</span>'
    : '<span class="badge badge-absent">Absent</span>';
}

/** Local calendar date as YYYY-MM-DD (avoids UTC off-by-one from toISOString). */
export function todayISO() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

export function formatDate(iso) {
  if (!iso) return "—";
  const day = new Date(`${String(iso).slice(0, 10)}T00:00:00`);
  if (Number.isNaN(day.getTime())) return String(iso);
  return day.toLocaleDateString(undefined, {
    weekday: "short",
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function formatDateTime(iso) {
  if (!iso) return "—";
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return String(iso);
  return at.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function plural(count, singular, pluralForm = `${singular}s`) {
  return `${count} ${count === 1 ? singular : pluralForm}`;
}

/** Replace a select's options while keeping its current value when possible. */
export function setOptions(select, html, preferred) {
  const wanted = preferred !== undefined ? preferred : select.value;
  select.innerHTML = html;
  const target = String(wanted ?? "");
  const match = Array.from(select.options).find((option) => option.value === target);
  select.value = match ? match.value : (select.options[0]?.value ?? "");
}
