/* ==========================================================================
   Dashboard view
   ========================================================================== */

import { api, notifyError } from "../api.js";
import { state } from "../config.js";
import { escapeHtml, formatPercent, plural, qs, rateBlock, scopedStudentId } from "../utils.js";

let dashboardRequest = 0;

function statCard(label, value) {
  return `<div class="stat-card">
      <p class="stat-label">${escapeHtml(label)}</p>
      <p class="stat-value">${escapeHtml(value)}</p>
    </div>`;
}

export async function renderDashboard() {
  const requestId = ++dashboardRequest;
  const filter = qs("#dash-course-filter");
  try {
    const courses = await api("/api/courses", { auth: true });
    if (requestId !== dashboardRequest) return;

    const previous = filter.value || state.dashboardCourseId;
    filter.innerHTML =
      '<option value="">All courses</option>' +
      courses
        .map(
          (course) => `<option value="${course.id}">${escapeHtml(course.code)} · ${escapeHtml(course.title)}</option>`,
        )
        .join("");
    filter.value = courses.some((course) => String(course.id) === String(previous)) ? String(previous) : "";
    state.dashboardCourseId = filter.value;

    const summary = await api(
      state.dashboardCourseId
        ? `/api/summary?course_id=${encodeURIComponent(state.dashboardCourseId)}`
        : "/api/summary",
      { auth: true },
    );
    if (requestId !== dashboardRequest) return;

    const ownId = scopedStudentId();
    if (ownId !== null) {
      summary.students = summary.students.filter((student) => student.student_id === ownId);
    }
    renderDashboardSummary(summary);
  } catch (error) {
    if (requestId === dashboardRequest) notifyError(error, "Could not load the dashboard.");
  }
}

export function renderDashboardSummary(summary) {
  const totals = summary.totals;
  const scopedCourse = summary.course_id ? summary.courses[0] : null;
  const scopeLabel = scopedCourse ? `${scopedCourse.code} · ${scopedCourse.title}` : "All courses";
  const ratePercent = totals.rate === null || totals.rate === undefined ? "—" : `${Math.round(totals.rate * 100)}%`;
  const fillWidth = totals.rate === null || totals.rate === undefined ? 0 : Math.round(totals.rate * 100);

  qs("#dash-stats").innerHTML = `
    <div class="stat-hero">
      <div>
        <p class="stat-hero-label">Attendance rate</p>
        <p class="stat-hero-value">${ratePercent}</p>
        <p class="stat-hero-sub">${totals.present} present · ${totals.absent} absent · ${totals.records} recorded marks</p>
      </div>
      <div class="stat-hero-bar">
        <div class="stat-hero-track" role="img" aria-label="Attendance rate ${ratePercent}">
          <div class="stat-hero-fill" style="width:${fillWidth}%"></div>
        </div>
        <p class="stat-hero-note">Scoped to ${escapeHtml(scopeLabel)}</p>
      </div>
    </div>
    <div class="stat-grid">
      ${statCard("Students", totals.students)}
      ${statCard("Courses", totals.courses)}
      ${statCard("Enrollments", totals.enrollments)}
      ${statCard("Classes taken", totals.sessions)}
    </div>`;

  const studentRows = summary.students
    .map(
      (student) => `
      <tr>
        <td><span class="cell-main">${escapeHtml(student.full_name)}</span><span class="cell-sub">${escapeHtml(student.email)}</span></td>
        <td><span class="code-text">${escapeHtml(student.student_code)}</span></td>
        <td class="num">${student.present}</td>
        <td class="num">${student.absent}</td>
        <td class="num">${formatPercent(student.rate)}</td>
        <td>${rateBlock(student.rate)}</td>
      </tr>`,
    )
    .join("");
  qs("#dash-students-body").innerHTML =
    studentRows || '<tr><td colspan="6"><div class="empty">No students in this scope yet.</div></td></tr>';
  qs("#dash-students-meta").textContent = plural(summary.students.length, "student");

  const courseRows = summary.courses
    .map(
      (course) => `
      <tr>
        <td><span class="cell-main">${escapeHtml(course.code)}</span><span class="cell-sub">${escapeHtml(course.title)}</span></td>
        <td class="num">${course.enrolled_count}</td>
        <td class="num">${course.sessions}</td>
        <td class="num">${course.present}</td>
        <td class="num">${course.absent}</td>
        <td>${rateBlock(course.rate)}</td>
      </tr>`,
    )
    .join("");
  qs("#dash-courses-body").innerHTML =
    courseRows || '<tr><td colspan="6"><div class="empty">No courses in this scope yet.</div></td></tr>';
  qs("#dash-courses-meta").textContent = plural(summary.courses.length, "course");
}
