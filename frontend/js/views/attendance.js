/* ==========================================================================
   Attendance view (single entry, bulk roster dialog, filtered records list)
   ========================================================================== */

import { api, notifyError } from "../api.js";
import { state } from "../config.js";
import { closeModal, confirmDialog, openModal, toast } from "../ui.js";
import {
  escapeHtml,
  formatDate,
  formatDateTime,
  isInstructor,
  plural,
  qs,
  qsa,
  scopedStudentId,
  setOptions,
  statusBadge,
  todayISO,
} from "../utils.js";

let attendanceRequest = 0;
let recordsRequest = 0;

export async function renderAttendance() {
  const requestId = ++attendanceRequest;
  let courses;
  let students;
  try {
    [courses, students] = await Promise.all([
      api("/api/courses", { auth: true }),
      api("/api/students", { auth: true }),
    ]);
  } catch (error) {
    if (requestId === attendanceRequest) notifyError(error, "Could not load the attendance screen.");
    return;
  }
  if (requestId !== attendanceRequest) return;
  state.lastCourses = courses;
  state.lastStudents = students;

  const courseOptions = courses
    .map((course) => `<option value="${course.id}">${escapeHtml(course.code)} · ${escapeHtml(course.title)}</option>`)
    .join("");
  setOptions(qs("#filter-course"), `<option value="">All courses</option>${courseOptions}`);
  setOptions(
    qs("#filter-student"),
    '<option value="">All students</option>' +
      students
        .map(
          (student) =>
            `<option value="${student.id}">${escapeHtml(student.full_name)} (${escapeHtml(student.student_code)})</option>`,
        )
        .join(""),
  );

  const today = todayISO();
  ["#filter-from", "#filter-to"].forEach((selector) => {
    qs(selector).max = today;
  });

  await loadRecords();
}

export async function openAddAttendanceDialog() {
  if (!state.lastCourses.length) {
    state.lastCourses = await api("/api/courses", { auth: true });
  }
  if (!state.lastStudents.length) {
    state.lastStudents = await api("/api/students", { auth: true });
  }
  const courses = state.lastCourses;
  const students = state.lastStudents;
  const courseOptions =
    '<option value="">Select a course</option>' +
    courses
      .map((course) => `<option value="${course.id}">${escapeHtml(course.code || course.textContent)}</option>`)
      .join("");
  const studentOptions = students
    .map(
      (student) =>
        `<option value="${student.id}">${escapeHtml(student.full_name)}${
          student.student_code ? ` (${escapeHtml(student.student_code)})` : ""
        }</option>`,
    )
    .join("");
  const modal = openModal({
    title: "Add Attendance",
    subtitle: "Record attendance for one student.",
    size: "sm",
    body: `
      <form id="add-attendance-form" class="form-grid" style="padding:0" novalidate>
        <label class="field span-2"><span>Course</span><select id="add-attendance-course" required>${courseOptions}</select></label>
        <label class="field span-2"><span>Student</span><select id="add-attendance-student" required>${studentOptions}</select></label>
        <label class="field"><span>Date</span><input id="add-attendance-date" type="date" max="${todayISO()}" value="${todayISO()}" required /></label>
        <label class="field"><span>Status</span><select id="add-attendance-status" required><option value="present">Present</option><option value="absent">Absent</option></select></label>
        <div class="form-error span-2" id="add-attendance-error" hidden></div>
        <div class="modal-actions span-2">
          <button class="btn btn-ghost" type="button" data-modal-close>Cancel</button>
          <button class="btn btn-primary" type="submit">Save</button>
        </div>
      </form>`,
  });
  qs("#add-attendance-form", modal).addEventListener("submit", async (event) => {
    event.preventDefault();
    const errorBox = qs("#add-attendance-error", modal);
    errorBox.hidden = true;
    const button = qs('button[type="submit"]', modal);
    button.disabled = true;
    try {
      const { data: record, status } = await api("/api/attendance", {
        method: "POST",
        body: {
          course_id: Number(qs("#add-attendance-course", modal).value),
          student_id: Number(qs("#add-attendance-student", modal).value),
          date: qs("#add-attendance-date", modal).value,
          status: qs("#add-attendance-status", modal).value,
        },
        auth: true,
        raw: true,
      });
      closeModal();
      toast(
        status === 201
          ? `Recorded ${record.student_name} as ${record.status} for ${record.course_code}.`
          : `Updated existing record: ${record.student_name} is now ${record.status}.`,
        "success",
      );
      await loadRecords();
    } catch (error) {
      errorBox.textContent = error.message || "Could not save attendance.";
      errorBox.hidden = false;
    } finally {
      button.disabled = false;
    }
  });
}

export async function openBulkAttendanceDialog(preferredCourseId = "") {
  if (!state.lastCourses.length) {
    state.lastCourses = await api("/api/courses", { auth: true });
  }
  const courses = state.lastCourses;
  const courseOptions =
    '<option value="">Select a course</option>' +
    courses
      .map((course) => `<option value="${course.id}">${escapeHtml(course.code || course.textContent)}</option>`)
      .join("");
  const modal = openModal({
    title: "Add bulk Attendance",
    subtitle: "Choose a course and date, mark the roster, then save the changes.",
    size: "lg",
    body: `
      <form id="add-bulk-attendance-form" novalidate>
        <div class="toolbar toolbar-tight" style="padding:0 0 1rem">
          <label class="field field-grow"><span>Course</span><select id="bulk-attendance-course" required>${courseOptions}</select></label>
          <label class="field"><span>Session date</span><input id="bulk-attendance-date" type="date" max="${todayISO()}" value="${todayISO()}" required /></label>
          <button class="btn btn-secondary" id="bulk-attendance-load" type="button">Load roster</button>
        </div>
        <div class="bulk-roster-toolbar" id="bulk-roster-toolbar" hidden>
          <button class="bulk-status-toggle" type="button" data-bulk-status="present">All present</button>
          <button class="bulk-status-toggle" type="button" data-bulk-status="absent">All absent</button>
        </div>
        <div class="roster-body" id="bulk-attendance-roster"><p class="empty">Loading roster…</p></div>
        <div class="form-error span-2" id="bulk-attendance-error" hidden></div>
        <div class="modal-actions">
          <button class="btn btn-ghost" type="button" data-modal-close>Cancel</button>
          <button class="btn btn-primary" type="submit">Save Changes</button>
        </div>
      </form>`,
  });
  qs("#bulk-attendance-course", modal).value = preferredCourseId
    ? String(preferredCourseId)
    : qs("#bulk-attendance-course", modal).options[1]?.value || "";

  const loadBulkRoster = async () => {
    const body = qs("#bulk-attendance-roster", modal);
    const toolbar = qs("#bulk-roster-toolbar", modal);
    const courseId = Number(qs("#bulk-attendance-course", modal).value);
    if (!courseId) {
      toolbar.hidden = true;
      body.innerHTML = '<p class="empty">Select a course to load its roster.</p>';
      return;
    }
    toolbar.hidden = true;
    body.innerHTML = '<p class="empty">Loading roster…</p>';
    try {
      const date = qs("#bulk-attendance-date", modal).value;
      const roster = await api(`/api/attendance/roster?course_id=${courseId}&date=${encodeURIComponent(date)}`, {
        auth: true,
      });
      if (!roster.records.length) {
        toolbar.hidden = true;
        body.innerHTML = '<p class="empty">No students are enrolled in this course.</p>';
        return;
      }
      toolbar.hidden = false;
      body.innerHTML = roster.records
        .map(
          (record) => `
            <div class="roster-row" data-bulk-student-id="${record.student_id}">
              <div class="roster-who">
                <span class="roster-name">${escapeHtml(record.full_name)}</span>
                <span class="roster-code">${escapeHtml(record.student_code)}</span>
              </div>
              <div class="segmented" role="radiogroup" aria-label="Attendance for ${escapeHtml(record.full_name)}">
                <input type="radio" id="bulk-${record.student_id}-present" name="bulk-${record.student_id}" value="present" ${record.status === "present" ? "checked" : ""} />
                <label for="bulk-${record.student_id}-present" class="seg-present">Present</label>
                <input type="radio" id="bulk-${record.student_id}-absent" name="bulk-${record.student_id}" value="absent" ${record.status === "absent" ? "checked" : ""} />
                <label for="bulk-${record.student_id}-absent" class="seg-absent">Absent</label>
              </div>
            </div>`,
        )
        .join("");
    } catch (error) {
      body.innerHTML = `<div class="empty error">${escapeHtml(error.message || "Could not load the roster.")}</div>`;
    }
  };

  qs("#bulk-attendance-load", modal).addEventListener("click", loadBulkRoster);
  qs("#bulk-attendance-course", modal).addEventListener("change", loadBulkRoster);
  qs("#bulk-attendance-date", modal).addEventListener("change", loadBulkRoster);
  qsa("[data-bulk-status]", modal).forEach((button) =>
    button.addEventListener("click", () => {
      const status = button.dataset.bulkStatus;
      qsa(`#bulk-attendance-roster input[value="${status}"]`, modal).forEach((input) => {
        input.checked = true;
      });
    }),
  );
  qs("#add-bulk-attendance-form", modal).addEventListener("submit", async (event) => {
    event.preventDefault();
    const errorBox = qs("#bulk-attendance-error", modal);
    errorBox.hidden = true;
    const button = qs('button[type="submit"]', modal);
    button.disabled = true;
    try {
      const courseId = Number(qs("#bulk-attendance-course", modal).value);
      const date = qs("#bulk-attendance-date", modal).value;
      const records = qsa("#bulk-attendance-roster .roster-row", modal)
        .map((row) => {
          const checked = qs('input[type="radio"]:checked', row);
          return checked ? { student_id: Number(row.dataset.bulkStudentId), status: checked.value } : null;
        })
        .filter(Boolean);
      if (!records.length) throw new Error("Choose Present or Absent for at least one student.");
      const saved = await api("/api/attendance/roster", {
        method: "PUT",
        body: { course_id: courseId, date, records },
        auth: true,
      });
      closeModal();
      toast(`Saved attendance for ${plural(saved.records.length, "student")} in ${saved.course_code}.`, "success");
      await loadRecords();
    } catch (error) {
      errorBox.textContent = error.message || "Could not save bulk attendance.";
      errorBox.hidden = false;
    } finally {
      button.disabled = false;
    }
  });
  loadBulkRoster();
}

export async function loadRecords() {
  const requestId = ++recordsRequest;
  const tbody = qs("#records-body");
  const meta = qs("#records-meta");

  const params = new URLSearchParams();
  const courseId = qs("#filter-course").value;
  const studentId = qs("#filter-student").value;
  const status = qs("#filter-status").value;
  const from = qs("#filter-from").value;
  const to = qs("#filter-to").value;
  const ownId = scopedStudentId();
  if (ownId !== null) {
    params.set("student_id", ownId);
  } else if (studentId) {
    params.set("student_id", studentId);
  }
  if (courseId) params.set("course_id", courseId);
  if (status) params.set("status", status);
  if (from) params.set("from", from);
  if (to) params.set("to", to);
  const query = params.toString();

  try {
    const records = await api(`/api/attendance${query ? `?${query}` : ""}`, { auth: true });
    if (requestId !== recordsRequest) return;
    state.lastRecords = records;
    const instructor = isInstructor();

    tbody.innerHTML =
      records
        .map((record) => {
          const nextStatus = record.status === "present" ? "absent" : "present";
          const toggleLabel = nextStatus === "absent" ? "Mark absent" : "Mark present";
          const updated = `${formatDateTime(record.updated_at)}${record.marked_by ? ` · ${escapeHtml(record.marked_by)}` : ""}`;
          return `
            <tr>
              <td style="white-space: nowrap">${formatDate(record.date)}</td>
              <td><span class="cell-main">${escapeHtml(record.student_name)}</span><span class="cell-sub">${escapeHtml(record.student_code)}</span></td>
              <td><span class="cell-main">${escapeHtml(record.course_code)}</span><span class="cell-sub">${escapeHtml(record.course_title)}</span></td>
              <td>${statusBadge(record.status)}</td>
              <td><span class="cell-sub">${updated}</span></td>
              ${
                instructor
                  ? `<td class="actions-cell instructor-only">
                       <button class="btn btn-ghost btn-sm" type="button" data-toggle-record="${record.id}">${toggleLabel}</button>
                       <button class="btn btn-danger-ghost btn-sm" type="button" data-delete-record="${record.id}">Delete</button>
                     </td>`
                  : ""
              }
            </tr>`;
        })
        .join("") ||
      `<tr><td colspan="${instructor ? 6 : 5}"><div class="empty">No attendance records match these filters.</div></td></tr>`;

    meta.textContent = `${plural(records.length, "record")}${query ? " matching the current filters" : ""}`;
  } catch (error) {
    if (requestId !== recordsRequest) return;
    state.lastRecords = [];
    tbody.innerHTML = `<tr><td colspan="6"><div class="empty error">${escapeHtml(
      (error && error.message) || "Could not load attendance records.",
    )}</div></td></tr>`;
    meta.textContent = "";
  }
}

export function clearRecordFilters() {
  ["#filter-course", "#filter-student", "#filter-status", "#filter-from", "#filter-to"].forEach((selector) => {
    qs(selector).value = "";
  });
  loadRecords();
}

export async function toggleRecord(recordId) {
  const record = state.lastRecords.find((item) => item.id === recordId);
  if (!record) return;
  const nextStatus = record.status === "present" ? "absent" : "present";
  try {
    await api(`/api/attendance/${recordId}`, {
      method: "PATCH",
      body: { status: nextStatus },
      auth: true,
    });
    toast(
      `Marked ${record.student_name} ${nextStatus} for ${record.course_code} on ${formatDate(record.date)}.`,
      "success",
    );
    await loadRecords();
  } catch (error) {
    notifyError(error, "Could not update the record.");
  }
}

export function confirmDeleteRecord(record) {
  confirmDialog({
    title: "Delete attendance record?",
    message: `Delete the <strong>${record.status}</strong> mark for <strong>${escapeHtml(
      record.student_name,
    )}</strong> in <strong>${escapeHtml(record.course_code)}</strong> on ${formatDate(
      record.date,
    )}? The student will show as unmarked for that session.`,
    confirmLabel: "Delete record",
    onConfirm: async () => {
      await api(`/api/attendance/${record.id}`, { method: "DELETE", auth: true });
      closeModal();
      toast(`Deleted attendance record for ${record.student_name}.`, "success");
      await loadRecords();
    },
  });
}

export function handleRecordsTableClick(event) {
  const toggleBtn = event.target.closest("[data-toggle-record]");
  if (toggleBtn) {
    toggleRecord(Number(toggleBtn.dataset.toggleRecord));
    return;
  }
  const deleteBtn = event.target.closest("[data-delete-record]");
  if (deleteBtn) {
    const record = state.lastRecords.find((item) => item.id === Number(deleteBtn.dataset.deleteRecord));
    if (record) confirmDeleteRecord(record);
  }
}
