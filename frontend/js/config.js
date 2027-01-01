/* ==========================================================================
   Configuration & shared application state
   ========================================================================== */

export const DEMO_PASSWORDS = {
  instructor: "instructor123",
  student: "student123",
};

export const VIEWS = ["dashboard", "students", "courses", "attendance"];
export const COURSE_SCHEDULES = [
  "Mon & Wed · 10:00-11:30",
  "Mon & Wed · 13:00-14:30",
  "Tue & Thu · 09:00-10:30",
  "Tue & Thu · 11:00-12:30",
  "Fri · 10:00-13:00",
];

export const FIELD_LABELS = {
  full_name: "Full name",
  email: "Email",
  phone: "Phone",
  code: "Course code",
  title: "Title",
  instructor_id: "Instructor",
  schedule: "Schedule",
  student_id: "Student",
  course_id: "Course",
  date: "Date",
  status: "Status",
  records: "Roster",
  password: "Password",
};

export const state = {
  user: null,
  studentProfile: null,
  instructors: [],
  view: "dashboard",
  dashboardCourseId: "",
  roster: null,
  rosterMarks: {},
  pendingRosterCourse: null,
  lastStudents: [],
  lastCourses: [],
  lastRecords: [],
};
