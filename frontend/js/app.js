/* ==========================================================================
   NDyo Training Institute - Records & Attendance Portal
   Entry point wiring navigation, auth and view modules (native ES modules).
   ========================================================================== */

import { loadLoginOptions, loginAs, logout, renderAuthArea, restoreSession, setOnLoginSuccess } from "./auth.js";
import { VIEWS, state } from "./config.js";
import { closeModal, getActiveModal } from "./ui.js";
import { qs, qsa } from "./utils.js";
import {
  clearRecordFilters,
  handleRecordsTableClick,
  loadRecords,
  openAddAttendanceDialog,
  openBulkAttendanceDialog,
  renderAttendance,
} from "./views/attendance.js";
import { handleCoursesTableClick, openCourseForm, renderCourses, scheduleCourseSearch } from "./views/courses.js";
import { renderDashboard } from "./views/dashboard.js";
import {
  handleStudentsTableClick,
  openStudentForm,
  renderStudents,
  scheduleStudentSearch,
} from "./views/students.js";

function showView(name) {
  if (!VIEWS.includes(name)) name = "dashboard";
  state.view = name;
  VIEWS.forEach((view) => {
    qs(`#view-${view}`).hidden = view !== name;
  });
  qsa(".tab").forEach((tab) => {
    const active = tab.dataset.view === name;
    tab.classList.toggle("is-active", active);
    tab.setAttribute("aria-selected", active ? "true" : "false");
  });
  renderCurrentView();
}

function renderCurrentView() {
  switch (state.view) {
    case "students":
      return renderStudents();
    case "courses":
      return renderCourses();
    case "attendance":
      return renderAttendance();
    default:
      return renderDashboard();
  }
}

function bindEvents() {
  // Tabs
  qsa(".tab").forEach((tab) => tab.addEventListener("click", () => showView(tab.dataset.view)));

  // Auth buttons: role buttons live on the login card, logout in the header
  qs("#login-screen").addEventListener("click", (event) => {
    const loginBtn = event.target.closest("[data-login]");
    if (loginBtn) loginAs(loginBtn.dataset.login);
  });
  qs("#auth-area").addEventListener("click", (event) => {
    if (event.target.closest("#logout-btn")) logout();
  });

  // Dashboard
  qs("#dash-course-filter").addEventListener("change", () => {
    state.dashboardCourseId = qs("#dash-course-filter").value;
    renderDashboard();
  });

  // Students
  qs("#student-search").addEventListener("input", scheduleStudentSearch);
  qs("#student-course-filter").addEventListener("change", () => renderStudents());
  qs("#add-student-btn").addEventListener("click", () => openStudentForm(null));
  qs("#students-body").addEventListener("click", handleStudentsTableClick);

  // Courses
  qs("#course-search").addEventListener("input", scheduleCourseSearch);
  qs("#add-course-btn").addEventListener("click", () => openCourseForm(null));
  qs("#courses-body").addEventListener("click", (event) =>
    handleCoursesTableClick(event, {
      onOpenRoster: (courseId) => {
        showView("attendance");
        openBulkAttendanceDialog(courseId);
      },
    }),
  );

  // Attendance
  qs("#add-attendance-btn").addEventListener("click", openAddAttendanceDialog);
  qs("#add-bulk-attendance-btn").addEventListener("click", () => openBulkAttendanceDialog());
  qs("#records-filters").addEventListener("change", (event) => {
    if (event.target.matches("select, input")) loadRecords();
  });
  qs("#filter-clear-btn").addEventListener("click", clearRecordFilters);
  qs("#records-body").addEventListener("click", handleRecordsTableClick);

  // Escape closes any open modal
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && getActiveModal()) closeModal();
  });
}

async function init() {
  setOnLoginSuccess(showView);
  bindEvents();
  await Promise.all([loadLoginOptions(), restoreSession()]);
  renderAuthArea();
  if (state.user) showView("dashboard");
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
