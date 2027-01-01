/* ==========================================================================
   Students view (+ detail modal, add/edit, delete, enrollments)
   ========================================================================== */

import { ApiError, api, notifyError } from "../api.js";
import { state } from "../config.js";
import { closeModal, confirmDialog, openModal, toast, wireForm } from "../ui.js";
import {
  escapeHtml,
  formatDate,
  formatPercent,
  isInstructor,
  plural,
  qs,
  rateBlock,
  scopedStudentId,
} from "../utils.js";

let studentsRequest = 0;
let studentSearchTimer = null;

export function scheduleStudentSearch() {
  clearTimeout(studentSearchTimer);
  studentSearchTimer = setTimeout(() => renderStudents(), 250);
}

export async function renderStudents() {
  const requestId = ++studentsRequest;
  const search = qs("#student-search");
  const courseFilter = qs("#student-course-filter");
  const tbody = qs("#students-body");

  try {
    const courses = await api("/api/courses", { auth: true });
    if (requestId !== studentsRequest) return;
    const previousCourse = courseFilter.value;
    courseFilter.innerHTML =
      '<option value="">All courses</option>' +
      courses
        .map(
          (course) => `<option value="${course.id}">${escapeHtml(course.code)} · ${escapeHtml(course.title)}</option>`,
        )
        .join("");
    courseFilter.value = courses.some((course) => String(course.id) === previousCourse) ? previousCourse : "";

    const params = new URLSearchParams();
    const term = search.value.trim();
    if (term) params.set("q", term);
    if (courseFilter.value) params.set("course_id", courseFilter.value);
    const query = params.toString();

    let students = await api(`/api/students${query ? `?${query}` : ""}`, { auth: true });
    const ownId = scopedStudentId();
    if (ownId !== null) {
      students = students.filter((student) => student.id === ownId);
    }
    if (requestId !== studentsRequest) return;
    state.lastStudents = students;

    const instructor = isInstructor();
    tbody.innerHTML =
      students
        .map((student) => {
          const chips = student.enrollments.length
            ? `<div class="chips">${student.enrollments
                .map(
                  (enrollment) =>
                    `<button class="chip" type="button" data-view-student="${student.id}" title="${escapeHtml(
                      enrollment.title,
                    )} · ${formatPercent(enrollment.attendance.rate)} attendance">${escapeHtml(enrollment.code)}</button>`,
                )
                .join("")}</div>`
            : '<span class="muted">Not enrolled</span>';
          return `
            <tr>
              <td><span class="code-text">${escapeHtml(student.student_code)}</span></td>
              <td><span class="cell-main">${escapeHtml(student.full_name)}</span><span class="cell-sub">${escapeHtml(student.email)}</span></td>
              <td>${chips}</td>
              <td class="actions-cell">
                <button class="btn btn-ghost btn-sm" type="button" data-view-student="${student.id}">View</button>
                ${
                  instructor
                    ? `<button class="btn btn-ghost btn-sm instructor-only" type="button" data-edit-student="${student.id}">Edit</button>
                       <button class="btn btn-danger-ghost btn-sm instructor-only" type="button" data-delete-student="${student.id}">Delete</button>`
                    : ""
                }
              </td>
            </tr>`;
        })
        .join("") ||
      '<tr><td colspan="4"><div class="empty">No students match your search or course filter.</div></td></tr>';

    const scopedCourse = courses.find((course) => String(course.id) === courseFilter.value);
    const parts = [];
    if (term) parts.push(`matching “${term}”`);
    if (scopedCourse) parts.push(`in ${scopedCourse.code}`);
    qs("#students-meta").textContent =
      `${plural(students.length, "student")}${parts.length ? ` ${parts.join(" ")}` : ""}`;
  } catch (error) {
    if (requestId !== studentsRequest) return;
    state.lastStudents = [];
    tbody.innerHTML = `<tr><td colspan="4"><div class="empty error">${escapeHtml(
      (error && error.message) || "Could not load students.",
    )}</div></td></tr>`;
    qs("#students-meta").textContent = "";
    notifyError(error, "Could not load students.");
  }
}

export function openStudentForm(student = null) {
  const editing = Boolean(student);
  const modal = openModal({
    title: editing ? `Edit ${student.full_name}` : "Add student",
    subtitle: editing ? `${student.student_code}` : "Student code (STU-0001, …) will be generated automatically.",
    body: `
      <form id="student-form" novalidate>
        <div class="form-grid" style="padding: 0">
          <label class="field span-2">
            <span>Full name *</span>
            <input type="text" id="student-name" maxlength="80" required autocomplete="off"
              placeholder="e.g. Ada Lovelace" value="${editing ? escapeHtml(student.full_name) : ""}" />
          </label>
          <label class="field">
            <span>Email *</span>
            <input type="email" id="student-email" maxlength="120" required autocomplete="off"
              placeholder="name@student.example.edu" value="${editing ? escapeHtml(student.email) : ""}" />
          </label>
          <label class="field">
            <span>Phone</span>
            <input type="tel" id="student-phone" maxlength="20" autocomplete="off"
              placeholder="+1 555 0100" value="${editing ? escapeHtml(student.phone || "") : ""}" />
          </label>
        </div>
        <div class="form-error" id="student-form-error" hidden style="margin-top: 0.9rem"></div>
        <div class="modal-actions">
          <button class="btn btn-ghost" type="button" data-modal-close>Cancel</button>
          <button class="btn btn-primary" type="submit">${editing ? "Save changes" : "Add student"}</button>
        </div>
      </form>`,
  });

  wireForm(modal, "#student-form", "#student-form-error", async () => {
    const payload = {
      full_name: qs("#student-name", modal).value,
      email: qs("#student-email", modal).value,
      phone: qs("#student-phone", modal).value.trim() || null,
    };
    if (!payload.full_name.trim() || !payload.email.trim()) {
      throw new ApiError("Full name and email are required.", 422);
    }
    const saved = await api(editing ? `/api/students/${student.id}` : "/api/students", {
      method: editing ? "PUT" : "POST",
      body: payload,
      auth: true,
    });
    closeModal();
    toast(editing ? `Updated ${saved.full_name}.` : `Added ${saved.full_name} (${saved.student_code}).`, "success");
    await renderStudents();
  });
}

export function confirmDeleteStudent(student) {
  confirmDialog({
    title: "Delete student?",
    message: `Delete <strong>${escapeHtml(student.full_name)}</strong> (${escapeHtml(
      student.student_code,
    )}) and all of their course enrollments? Students with attendance records cannot be deleted.`,
    confirmLabel: "Delete student",
    onConfirm: async () => {
      await api(`/api/students/${student.id}`, { method: "DELETE", auth: true });
      closeModal();
      toast(`Deleted ${student.full_name}.`, "success");
      await renderStudents();
    },
  });
}

function buildStudentDetailBody(student, courses) {
  const instructor = isInstructor();
  const enrollments = student.enrollments
    .map((enrollment) => {
      const stats = enrollment.attendance.total
        ? `<span class="enroll-meta">${enrollment.attendance.present}/${enrollment.attendance.total} present</span>${rateBlock(
            enrollment.attendance.rate,
          )}`
        : '<span class="badge badge-none">No attendance yet</span>';
      return `
        <div class="enroll-item">
          <div class="enroll-info">
            <span class="chip">${escapeHtml(enrollment.code)}</span>
            <div>
              <p class="enroll-title">${escapeHtml(enrollment.title)}</p>
              <p class="enroll-meta">${escapeHtml(enrollment.instructor_name)} · enrolled ${formatDate(enrollment.enrolled_at)}</p>
            </div>
          </div>
          <div class="enroll-side">
            ${stats}
            ${
              instructor
                ? `<button class="btn btn-danger-ghost btn-sm" type="button"
                     data-remove-enrollment="${enrollment.enrollment_id}"
                     data-course-code="${escapeHtml(enrollment.code)}"
                     data-attendance-count="${enrollment.attendance.total}">Remove</button>`
                : ""
            }
          </div>
        </div>`;
    })
    .join("");

  const enrolledCourseIds = new Set(student.enrollments.map((enrollment) => enrollment.course_id));
  const available = courses.filter((course) => !enrolledCourseIds.has(course.id));

  let enrollSection;
  if (!instructor) {
    enrollSection = "";
  } else if (available.length) {
    enrollSection = `
      <form class="enroll-form" id="enroll-form" novalidate>
        <label class="field">
          <span>Enroll in another course</span>
          <select id="enroll-course">
            ${available
              .map(
                (course) =>
                  `<option value="${course.id}">${escapeHtml(course.code)} · ${escapeHtml(course.title)}</option>`,
              )
              .join("")}
          </select>
        </label>
        <button class="btn btn-primary" type="submit">Enroll student</button>
      </form>
      <div class="form-error" id="enroll-error" hidden style="margin-top: 0.75rem"></div>`;
  } else {
    enrollSection = `<p class="hint">${escapeHtml(student.full_name)} is enrolled in every course in the catalogue.</p>`;
  }

  const overall = student.attendance.total
    ? `${student.attendance.present} present · ${student.attendance.absent} absent across ${plural(
        student.enrollments.length,
        "course",
      )}`
    : "No attendance recorded yet";

  return `
    <div class="detail-head">
      <div>
        <h3>${escapeHtml(student.full_name)}</h3>
        <p class="muted">${escapeHtml(student.student_code)} · joined ${formatDate(student.created_at)}</p>
      </div>
      <div>
        ${rateBlock(student.attendance.rate)}
        <p class="enroll-meta" style="margin-top: 0.3rem">${overall}</p>
      </div>
    </div>

    <dl class="detail-grid">
      <div><dt>Email</dt><dd style="min-width:220px">${escapeHtml(student.email)}</dd></div>
      <div><dt>Phone</dt><dd>${escapeHtml(student.phone || "—")}</dd></div>
    </dl>

    <div class="section-title">
      <h4>Course enrollments</h4>
      <span class="panel-meta">${plural(student.enrollments.length, "course")}</span>
    </div>
    <div class="enroll-list">
      ${enrollments || '<div class="empty">Not enrolled in any course yet.</div>'}
    </div>
    ${enrollSection}

    <div class="modal-actions">
      <button class="btn btn-secondary" type="button" data-modal-close>Close</button>
      ${instructor ? '<button class="btn btn-primary" type="button" id="detail-edit-btn">Edit details</button>' : ""}
    </div>`;
}

export async function openStudentDetail(studentId) {
  let student;
  let courses;
  try {
    [student, courses] = await Promise.all([
      api(`/api/students/${studentId}`, { auth: true }),
      api("/api/courses", { auth: true }),
    ]);
  } catch (error) {
    notifyError(error, "Could not load the student record.");
    return;
  }

  let modal;
  try {
    modal = openModal({
      title: "Student record",
      subtitle: "Enrollments and attendance totals",
      size: "lg",
      body: buildStudentDetailBody(student, courses),
    });
  } catch (error) {
    notifyError(error, "Could not open the student record.");
    return;
  }

  wireForm(modal, "#enroll-form", "#enroll-error", async () => {
    const courseId = Number(qs("#enroll-course", modal).value);
    if (!courseId) throw new ApiError("Choose a course first.", 422);
    const created = await api("/api/enrollments", {
      method: "POST",
      body: { student_id: student.id, course_id: courseId },
      auth: true,
    });
    toast(`Enrolled ${student.full_name} in ${created.course_code}.`, "success");
    await openStudentDetail(student.id);
    await renderStudents();
  });

  modal.addEventListener("click", (event) => {
    const removeBtn = event.target.closest("[data-remove-enrollment]");
    if (removeBtn) {
      const enrollmentId = Number(removeBtn.dataset.removeEnrollment);
      const courseCode = removeBtn.dataset.courseCode;
      const recordCount = Number(removeBtn.dataset.attendanceCount);
      confirmDialog({
        title: `Remove ${courseCode} enrollment?`,
        message: `Remove <strong>${escapeHtml(student.full_name)}</strong> from <strong>${escapeHtml(courseCode)}</strong>?${
          recordCount > 0 ? " Existing attendance records will be kept." : ""
        }`,
        confirmLabel: "Remove enrollment",
        onConfirm: async () => {
          await api(`/api/enrollments/${enrollmentId}`, { method: "DELETE", auth: true });
          closeModal();
          toast(`Removed ${student.full_name} from ${courseCode}.`, "success");
          await openStudentDetail(student.id);
          await renderStudents();
        },
      });
      return;
    }
    if (event.target.closest("#detail-edit-btn")) {
      openStudentForm(student);
    }
  });
}

export function handleStudentsTableClick(event) {
  const viewBtn = event.target.closest("[data-view-student]");
  if (viewBtn) {
    openStudentDetail(Number(viewBtn.dataset.viewStudent));
    return;
  }
  const editBtn = event.target.closest("[data-edit-student]");
  if (editBtn) {
    const student = state.lastStudents.find((item) => item.id === Number(editBtn.dataset.editStudent));
    if (student) openStudentForm(student);
    return;
  }
  const deleteBtn = event.target.closest("[data-delete-student]");
  if (deleteBtn) {
    const student = state.lastStudents.find((item) => item.id === Number(deleteBtn.dataset.deleteStudent));
    if (student) confirmDeleteStudent(student);
  }
}
