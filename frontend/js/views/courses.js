/* ==========================================================================
   Courses view (+ add/edit, delete)
   ========================================================================== */

import { ApiError, api, notifyError } from "../api.js";
import { COURSE_SCHEDULES, state } from "../config.js";
import { closeModal, confirmDialog, openModal, toast, wireForm } from "../ui.js";
import { escapeHtml, isInstructor, plural, qs } from "../utils.js";

let coursesRequest = 0;
let courseSearchTimer = null;

export function scheduleCourseSearch() {
  clearTimeout(courseSearchTimer);
  courseSearchTimer = setTimeout(() => renderCourses(), 250);
}

export async function renderCourses() {
  const requestId = ++coursesRequest;
  const search = qs("#course-search");
  const tbody = qs("#courses-body");

  try {
    const term = search.value.trim();
    const courses = await api(`/api/courses${term ? `?q=${encodeURIComponent(term)}` : ""}`, { auth: true });
    if (requestId !== coursesRequest) return;
    state.lastCourses = courses;

    const instructor = isInstructor();
    tbody.innerHTML =
      courses
        .map(
          (course) => `
          <tr>
            <td><span class="code-text">${escapeHtml(course.code)}</span></td>
            <td><span class="cell-main">${escapeHtml(course.title)}</span></td>
            <td>${escapeHtml(course.instructor_name)}</td>
            <td>${course.schedule ? escapeHtml(course.schedule) : '<span class="muted">—</span>'}</td>
            <td class="num">${course.enrolled_count}</td>
            <td class="actions-cell">
              ${
                instructor
                  ? `<button class="btn btn-ghost btn-sm instructor-only" type="button" data-course-roster="${course.id}">Roster</button>
                     <button class="btn btn-ghost btn-sm instructor-only" type="button" data-edit-course="${course.id}">Edit</button>
                     <button class="btn btn-danger-ghost btn-sm instructor-only" type="button" data-delete-course="${course.id}">Delete</button>`
                  : '<span class="muted">—</span>'
              }
            </td>
          </tr>`,
        )
        .join("") || '<tr><td colspan="6"><div class="empty">No courses match your search.</div></td></tr>';

    qs("#courses-meta").textContent = `${plural(courses.length, "course")}${term ? ` matching “${term}”` : ""}`;
  } catch (error) {
    if (requestId !== coursesRequest) return;
    state.lastCourses = [];
    tbody.innerHTML = `<tr><td colspan="6"><div class="empty error">${escapeHtml(
      (error && error.message) || "Could not load courses.",
    )}</div></td></tr>`;
    qs("#courses-meta").textContent = "";
    notifyError(error, "Could not load courses.");
  }
}

export async function openCourseForm(course = null) {
  if (!state.instructors.length) {
    try {
      const options = await api("/api/auth/options");
      state.instructors = options.instructors || [];
    } catch (error) {
      notifyError(error, "Could not load instructors.");
      return;
    }
  }
  const editing = Boolean(course);
  const selectedInstructorId = editing ? String(course.instructor_id) : "";
  const instructorOptions = state.instructors
    .map(
      (instructor) =>
        `<option value="${instructor.id}" ${String(instructor.id) === selectedInstructorId ? "selected" : ""}>${escapeHtml(
          instructor.full_name,
        )}</option>`,
    )
    .join("");
  const selectedSchedule = editing ? course.schedule || "" : "";
  const scheduleOptions =
    '<option value="">No fixed schedule</option>' +
    COURSE_SCHEDULES.map(
      (schedule) =>
        `<option value="${escapeHtml(schedule)}" ${schedule === selectedSchedule ? "selected" : ""}>${escapeHtml(
          schedule,
        )}</option>`,
    ).join("");
  const modal = openModal({
    title: editing ? `Edit ${course.code}` : "Add course",
    subtitle: editing
      ? "Changes apply to every screen immediately."
      : "Codes are stored in upper case; dashes and spaces are removed (cs-150 → CS150).",
    body: `
      <form id="course-form" novalidate>
        <div class="form-grid" style="padding: 0">
          <label class="field">
            <span>Course code *</span>
            <input type="text" id="course-code" class="input-upper" maxlength="12" required autocomplete="off"
              placeholder="e.g. CS101" value="${editing ? escapeHtml(course.code) : ""}" />
          </label>
          <label class="field">
            <span>Instructor *</span>
            <select id="course-instructor" required>
              <option value="" disabled ${selectedInstructorId ? "" : "selected"}>Select an instructor</option>
              ${instructorOptions}
            </select>
          </label>
          <label class="field span-2">
            <span>Title *</span>
            <input type="text" id="course-title" maxlength="100" required autocomplete="off"
              placeholder="e.g. Introduction to Computer Science" value="${editing ? escapeHtml(course.title) : ""}" />
          </label>
          <label class="field span-2">
            <span>Schedule (optional)</span>
            <select id="course-schedule">
              ${scheduleOptions}
            </select>
          </label>
        </div>
        <div class="form-error" id="course-form-error" hidden style="margin-top: 0.9rem"></div>
        <div class="modal-actions">
          <button class="btn btn-ghost" type="button" data-modal-close>Cancel</button>
          <button class="btn btn-primary" type="submit">${editing ? "Save changes" : "Add course"}</button>
        </div>
      </form>`,
  });

  wireForm(modal, "#course-form", "#course-form-error", async () => {
    const payload = {
      code: qs("#course-code", modal).value,
      title: qs("#course-title", modal).value,
      instructor_id: Number(qs("#course-instructor", modal).value),
      schedule: qs("#course-schedule", modal).value,
    };
    if (!payload.code.trim() || !payload.title.trim() || !payload.instructor_id) {
      throw new ApiError("Course code, title and instructor are required.", 422);
    }
    const saved = await api(editing ? `/api/courses/${course.id}` : "/api/courses", {
      method: editing ? "PUT" : "POST",
      body: payload,
      auth: true,
    });
    closeModal();
    toast(editing ? `Updated ${saved.code}.` : `Added ${saved.code} · ${saved.title}.`, "success");
    await renderCourses();
  });
}

export function confirmDeleteCourse(course) {
  confirmDialog({
    title: "Delete course?",
    message: `Delete <strong>${escapeHtml(course.code)} · ${escapeHtml(
      course.title,
    )}</strong>? Courses with enrolled students cannot be deleted — remove the enrollments first.`,
    confirmLabel: "Delete course",
    onConfirm: async () => {
      await api(`/api/courses/${course.id}`, { method: "DELETE", auth: true });
      closeModal();
      toast(`Deleted ${course.code}.`, "success");
      await renderCourses();
    },
  });
}

export function handleCoursesTableClick(event, { onOpenRoster } = {}) {
  const rosterBtn = event.target.closest("[data-course-roster]");
  if (rosterBtn) {
    if (onOpenRoster) onOpenRoster(rosterBtn.dataset.courseRoster);
    return;
  }
  const editBtn = event.target.closest("[data-edit-course]");
  if (editBtn) {
    const course = state.lastCourses.find((item) => item.id === Number(editBtn.dataset.editCourse));
    if (course) openCourseForm(course);
    return;
  }
  const deleteBtn = event.target.closest("[data-delete-course]");
  if (deleteBtn) {
    const course = state.lastCourses.find((item) => item.id === Number(deleteBtn.dataset.deleteCourse));
    if (course) confirmDeleteCourse(course);
  }
}
