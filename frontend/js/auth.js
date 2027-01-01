/* ==========================================================================
   Authentication UI (role dropdowns -> server-side HttpOnly session cookies)
   ========================================================================== */

import { api, setSessionExpiredHandler } from "./api.js";
import { DEMO_PASSWORDS, VIEWS, state } from "./config.js";
import { closeModal, getActiveModal, toast } from "./ui.js";
import { escapeHtml, initialsOf, qs, qsa } from "./utils.js";

let loginPending = false;
let onLoginSuccess = null;

export function setOnLoginSuccess(handler) {
  onLoginSuccess = handler;
}

export function renderAuthArea() {
  const area = qs("#auth-area");
  const role = state.user?.role;

  if (state.user) {
    area.innerHTML = `
      <div class="user-chip">
        <span class="avatar" aria-hidden="true">${escapeHtml(initialsOf(state.user.full_name))}</span>
        <span class="user-meta">
          <span class="user-name">${escapeHtml(state.user.full_name)}</span>
        </span>
        <button class="btn btn-ghost btn-sm" id="logout-btn" type="button">Log out</button>
      </div>`;
  } else {
    area.innerHTML = "";
  }

  document.body.classList.toggle("role-instructor", role === "instructor");
  document.body.classList.toggle("role-student", role === "student");
  document.body.classList.toggle("role-guest", !role);

  const signedIn = Boolean(state.user);
  qs("#login-screen").hidden = signedIn;
  qs("#app-shell").hidden = !signedIn;
}

/** Reset workspace state and clear rendered data so the next user starts cleanly. */
export function resetWorkspace() {
  if (getActiveModal()) closeModal();
  state.view = "dashboard";
  state.dashboardCourseId = "";
  state.roster = null;
  state.rosterMarks = {};
  state.pendingRosterCourse = null;
  state.lastStudents = [];
  state.lastCourses = [];
  state.lastRecords = [];

  // Clear previously rendered view data and filter selections
  [
    "#dash-stats",
    "#dash-students-body",
    "#dash-courses-body",
    "#students-body",
    "#courses-body",
    "#records-body",
  ].forEach((selector) => {
    const el = qs(selector);
    if (el) el.innerHTML = "";
  });
  ["#dash-students-meta", "#dash-courses-meta", "#students-meta", "#courses-meta", "#records-meta"].forEach(
    (selector) => {
      const el = qs(selector);
      if (el) el.textContent = "";
    },
  );
  ["#dash-course-filter", "#student-course-filter", "#filter-course"].forEach((selector) => {
    const el = qs(selector);
    if (el) el.innerHTML = '<option value="">All courses</option>';
  });
  const filterStudent = qs("#filter-student");
  if (filterStudent) filterStudent.innerHTML = '<option value="">All students</option>';
  ["#student-search", "#course-search", "#filter-status", "#filter-from", "#filter-to"].forEach((selector) => {
    const el = qs(selector);
    if (el) el.value = "";
  });

  VIEWS.forEach((view) => {
    qs(`#view-${view}`).hidden = view !== "dashboard";
  });
  qsa(".tab").forEach((tab) => {
    const active = tab.dataset.view === "dashboard";
    tab.classList.toggle("is-active", active);
    tab.setAttribute("aria-selected", active ? "true" : "false");
  });
}

export async function loadLoginOptions() {
  const instructorSelect = qs("#login-instructor-user");
  const studentSelect = qs("#login-student-user");
  if (!instructorSelect || !studentSelect) return;

  try {
    const options = await api("/api/auth/options");
    const prevInstructor = instructorSelect.value;
    const prevStudent = studentSelect.value;

    const instructors = options.instructors || [];
    state.instructors = instructors;
    instructorSelect.innerHTML =
      '<option value="" selected>Select an instructor</option>' +
      instructors
        .map((item) => `<option value="${escapeHtml(item.email)}">${escapeHtml(item.full_name)}</option>`)
        .join("");
    if (prevInstructor && instructors.some((item) => item.email === prevInstructor)) {
      instructorSelect.value = prevInstructor;
    }

    const students = options.students || [];
    studentSelect.innerHTML =
      '<option value="" selected>Select a student</option>' +
      students
        .map(
          (item) =>
            `<option value="${escapeHtml(item.email)}">${escapeHtml(item.full_name)} (${escapeHtml(item.student_code)})</option>`,
        )
        .join("");
    if (prevStudent && students.some((item) => item.email === prevStudent)) {
      studentSelect.value = prevStudent;
    }
  } catch (error) {
    toast((error && error.message) || "Could not load login options.", "error");
  }
}

export async function loginAs(role) {
  if (!DEMO_PASSWORDS[role] || loginPending) return;
  const selectId = role === "instructor" ? "#login-instructor-user" : "#login-student-user";
  const email = qs(selectId)?.value;
  if (!email) {
    toast(`Select ${role === "instructor" ? "an instructor" : "a student"} first.`, "error");
    return;
  }
  const credentials = { email, password: DEMO_PASSWORDS[role] };

  loginPending = true;
  try {
    const data = await api("/api/auth/login", { method: "POST", body: credentials });
    state.user = data.user;
    state.studentProfile = data.user.student_id ? { id: data.user.student_id, full_name: data.user.full_name } : null;
    renderAuthArea();
    toast(`Logged in as ${data.user.full_name} (${role === "instructor" ? "Instructor" : "Student"}).`, "success");
    if (onLoginSuccess) onLoginSuccess(state.view);
  } catch (error) {
    toast((error && error.message) || "Login failed.", "error");
  } finally {
    loginPending = false;
  }
}

export async function logout() {
  try {
    await api("/api/auth/logout", { method: "POST", auth: true, skipAuthHandler: true });
  } catch {
    /* session was already invalid - just clear local state */
  }
  clearSession();
  state.studentProfile = null;
  resetWorkspace();
  loadLoginOptions();
  toast("Logged out.", "info");
}

export function clearSession() {
  state.user = null;
  state.studentProfile = null;
  renderAuthArea();
}

export function handleSessionExpired(message) {
  clearSession();
  resetWorkspace();
  loadLoginOptions();
  toast(message || "Your session has expired. Please log in again.", "error");
}

export async function restoreSession() {
  try {
    state.user = await api("/api/auth/me", { auth: true, skipAuthHandler: true });
    state.studentProfile = state.user?.student_id ? { id: state.user.student_id, full_name: state.user.full_name } : null;
  } catch {
    state.user = null;
    state.studentProfile = null;
  }
}

setSessionExpiredHandler(handleSessionExpired);
