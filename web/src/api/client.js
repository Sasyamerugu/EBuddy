/**
 * API client for the Personalised Learning Buddy (the Institute).
 * Zero external dependencies - browser Fetch API only, same-origin requests.
 */
const ADMIN_TOKEN_KEY = 'ebuddy.adminToken';
const readAdminToken = () => { try { return localStorage.getItem(ADMIN_TOKEN_KEY) || ''; } catch (e) { return ''; } };
const saveAdminToken = (t) => { try { localStorage.setItem(ADMIN_TOKEN_KEY, t); } catch (e) { /* storage unavailable */ } };

class ApiClient {
  constructor(baseUrl = '') { this.baseUrl = baseUrl; }

  async _request(endpoint, options = {}, retried = false) {
    const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
    const isAdmin = endpoint.startsWith('/api/admin');
    const token = isAdmin ? readAdminToken() : '';
    if (token) headers['X-Admin-Token'] = token;
    const response = await fetch(`${this.baseUrl}${endpoint}`, { ...options, headers });
    // The server only asks for a token when ADMIN_TOKEN is set; ask the user once and retry.
    if (response.status === 401 && isAdmin && !retried) {
      const entered = window.prompt('This server requires an admin token (ADMIN_TOKEN). Enter it to continue:');
      if (entered) {
        saveAdminToken(entered.trim());
        return this._request(endpoint, options, true);
      }
    }
    if (!response.ok) {
      const body = await response.json().catch(() => ({ detail: response.statusText }));
      const detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
      throw new Error(detail || `HTTP ${response.status}`);
    }
    return response.json();
  }
  _get(p) { return this._request(p); }
  _send(method, p, body) { return this._request(p, { method, body: JSON.stringify(body || {}) }); }

  // Profiles, goals, tracks
  listStudents() { return this._get('/api/v2/students'); }
  listGoals(programmeId) { return this._get(`/api/v2/goals${programmeId ? `?programme_id=${encodeURIComponent(programmeId)}` : ''}`); }
  listTracks() { return this._get('/api/v2/tracks'); }
  skillNames() { return this._get('/api/v2/skills'); }
  resourceNames() { return this._get('/api/v2/resources/names'); }
  previewWeeklyHours(id, hours) { return this._send('POST', `/api/v2/students/${encodeURIComponent(id)}/preview/weekly-hours`, { weekly_hours: hours }); }
  setWeeklyHours(id, hours) { return this._send('POST', `/api/v2/students/${encodeURIComponent(id)}/weekly-hours`, { weekly_hours: hours }); }
  selectStudent(id, goalId = null) { return this._send('POST', `/api/v2/students/${encodeURIComponent(id)}/select`, { goal_id: goalId }); }
  createStudent(data) { return this._send('POST', '/api/v2/students', data); }
  earlierCourses(prog, sem) { return this._get(`/api/v2/programmes/${encodeURIComponent(prog)}/earlier-courses?semester=${sem}`); }
  studentIdAvailable(id) { return this._get(`/api/v2/students/${encodeURIComponent(id)}/available`); }
  getOverview(id) { return this._get(`/api/v2/students/${encodeURIComponent(id)}/overview`); }

  // Plan, learn, progress
  getPlanV2(id) { return this._get(`/api/v2/students/${encodeURIComponent(id)}/plan`); }
  acceptOptionalCourse(id, courseId) { return this._send('POST', `/api/v2/students/${encodeURIComponent(id)}/options/${encodeURIComponent(courseId)}/accept`, {}); }
  getLearnV2(id) { return this._get(`/api/v2/students/${encodeURIComponent(id)}/learn`); }
  listVideoTests(id, domain = 'sde', phaseId = null) {
    const qs = new URLSearchParams({ domain });
    if (phaseId) qs.set('phase_id', phaseId);
    return this._get(`/api/v2/students/${encodeURIComponent(id)}/videos/tests?${qs.toString()}`);
  }
  getVideoTest(id, videoId) { return this._get(`/api/v2/students/${encodeURIComponent(id)}/videos/${encodeURIComponent(videoId)}/test`); }
  listVideoAttempts(id, videoId) { return this._get(`/api/v2/students/${encodeURIComponent(id)}/videos/${encodeURIComponent(videoId)}/attempts`); }
  startVideoAttempt(id, videoId, forceNew = false) {
    return this._send('POST', `/api/v2/students/${encodeURIComponent(id)}/videos/${encodeURIComponent(videoId)}/attempts`, { force_new: forceNew });
  }
  saveVideoAnswer(id, attemptId, body) {
    return this._send('PUT', `/api/v2/students/${encodeURIComponent(id)}/video-test-attempts/${encodeURIComponent(attemptId)}/answer`, body);
  }
  submitVideoAttempt(id, attemptId, body = {}) {
    return this._send('POST', `/api/v2/students/${encodeURIComponent(id)}/video-test-attempts/${encodeURIComponent(attemptId)}/submit`, body);
  }
  getVideoAttemptReview(id, attemptId) {
    return this._get(`/api/v2/students/${encodeURIComponent(id)}/video-test-attempts/${encodeURIComponent(attemptId)}/review`);
  }
  recommendations(id, query) { return this._get(`/api/v2/students/${encodeURIComponent(id)}/recommendations${query ? `?query=${encodeURIComponent(query)}` : ''}`); }
  books(id) { return this._get(`/api/v2/students/${encodeURIComponent(id)}/books`); }
  getProgress(id) { return this._get(`/api/v2/students/${encodeURIComponent(id)}/progress`); }
  submitPractice(id, questionId, answer) { return this._send('POST', `/api/v2/students/${encodeURIComponent(id)}/practice`, { question_id: questionId, answer }); }
  addEvidence(id, data) { return this._send('POST', `/api/v2/students/${encodeURIComponent(id)}/evidence`, data); }
  getWeeklyRoadmap(id, week = 1) { return this._get(`/api/student/${encodeURIComponent(id)}/roadmap/weekly?week=${week}`); }
  getProposals(id) { return this._get(`/api/student/${encodeURIComponent(id)}/proposals`); }
  decideProposal(id, proposalId, approve, feedback = null) {
    return this._send('POST', `/api/student/${encodeURIComponent(id)}/proposals/${encodeURIComponent(proposalId)}/decide`, { approve, feedback });
  }

  // Adaptive diagnostic
  startDiagnostic(id) { return this._send('POST', '/api/diagnostic/start', { student_id: id }); }
  nextDiagnostic(id) { return this._get(`/api/diagnostic/${encodeURIComponent(id)}/next`); }
  answerDiagnostic(id, exerciseId, skillId, answer) {
    return this._send('POST', `/api/diagnostic/${encodeURIComponent(id)}/answer`, { exercise_id: exerciseId, skill_id: skillId, student_answer: answer });
  }

  // Core to M.Tech: deterministic interview rubric
  mtechInterview(id, topicId, response) {
    return this._send('POST', `/api/student/${encodeURIComponent(id)}/mtech/interview/evaluate`, { topic_id: topicId, response });
  }

  // Core to Core (research + industry routes)
  researchAreas(id) { return this._get(`/api/student/${encodeURIComponent(id)}/research-areas`); }
  readinessGate(id, areaId) { return this._get(`/api/student/${encodeURIComponent(id)}/readiness-gate${areaId ? `?area_id=${encodeURIComponent(areaId)}` : ''}`); }
  facultyMatches(id, areaIds) { return this._get(`/api/student/${encodeURIComponent(id)}/faculty-matches${areaIds ? `?area_ids=${encodeURIComponent(areaIds)}` : ''}`); }
  tasterTasks(id, areaId) { return this._get(`/api/student/${encodeURIComponent(id)}/taster-tasks${areaId ? `?area_id=${encodeURIComponent(areaId)}` : ''}`); }
  submitTaster(id, taskId, text) { return this._send('POST', `/api/student/${encodeURIComponent(id)}/taster-tasks/submit`, { task_id: taskId, submission_text: text }); }
  facultyProjects(id, facultyIds) { return this._get(`/api/student/${encodeURIComponent(id)}/faculty-projects?faculty_ids=${encodeURIComponent(facultyIds.join(','))}`); }
  coreProgress(id) { return this._get(`/api/student/${encodeURIComponent(id)}/core-progress`); }
  papers(id, areaId) { return this._get(`/api/student/${encodeURIComponent(id)}/papers${areaId ? `?area_id=${encodeURIComponent(areaId)}` : ''}`); }
  paper(id, paperId) { return this._get(`/api/student/${encodeURIComponent(id)}/paper/${encodeURIComponent(paperId)}`); }
  paperQuiz(id, paperId, answers) { return this._send('POST', `/api/student/${encodeURIComponent(id)}/paper/${encodeURIComponent(paperId)}/quiz`, { answers }); }
  paperSummary(id, paperId, text) { return this._send('POST', `/api/student/${encodeURIComponent(id)}/paper/${encodeURIComponent(paperId)}/summary`, { summary_text: text }); }
  industryRoadmap(id) { return this._get(`/api/student/${encodeURIComponent(id)}/industry-roadmap`); }
  weeklyFocus(id) { return this._get(`/api/student/${encodeURIComponent(id)}/weekly-focus`); }
  reviewSubmission(id, subId, score, reviewer, note) {
    return this._send('PATCH', `/api/admin/students/${encodeURIComponent(id)}/core-submissions/${encodeURIComponent(subId)}`, { score, reviewer, note });
  }

  // Core to M.Tech (computed from the student's profile and logged mocks; seed data is SAMPLE)
  mtech(id) { return this._get(`/api/student/${encodeURIComponent(id)}/mtech`); }
  mtechMock(id, body) { return this._send('POST', `/api/student/${encodeURIComponent(id)}/mtech/mocks`, body); }
  mtechResult(id, body) { return this._send('POST', `/api/student/${encodeURIComponent(id)}/mtech/post-result`, body); }

  // Chat
  chat(id, message) { return this._send('POST', '/api/chat', { student_id: id, message }); }

  // Adaptation simulator
  compareQuiz(id, body = {}) { return this._send('POST', `/api/sim/${encodeURIComponent(id)}/compare/quiz`, body); }
  runPreset(id, preset, body = {}) { return this._send('POST', `/api/sim/${encodeURIComponent(id)}/preset/${preset}`, body); }

  // Admin
  adminOverview() { return this._get('/api/admin/overview'); }
  adminStudent(id) { return this._get(`/api/admin/students/${encodeURIComponent(id)}`); }
  adminEditStudent(id, data) { return this._send('PATCH', `/api/admin/students/${encodeURIComponent(id)}`, data); }
  adminEditEvidence(id, data) { return this._send('PATCH', `/api/admin/students/${encodeURIComponent(id)}/evidence`, data); }
  adminCourses(q) { return this._get(`/api/admin/courses?q=${encodeURIComponent(q || '')}`); }
  adminEditCourse(courseId, data) { return this._send('PATCH', `/api/admin/courses/${encodeURIComponent(courseId)}`, data); }
  adminRules() { return this._get('/api/admin/rules'); }
  adminAddCourse(data) { return this._send('POST', '/api/admin/courses', data); }
  adminPreviewCourseTags(data) { return this._send('POST', '/api/admin/courses/tag-preview', data); }
  adminAddedCourses() { return this._get('/api/admin/courses/added'); }
  adminSlots() { return this._get('/api/admin/slots'); }
  adminEditRule(ruleId, parameters) { return this._send('PATCH', `/api/admin/rules/${encodeURIComponent(ruleId)}`, { parameters }); }
  adminReset() { return this._send('POST', '/api/admin/reset', {}); }
  adminReprocessLog() { return this._get('/api/admin/reprocess-log'); }
  getPersonas() { return this._get('/api/admin/personas'); }
  getHealth() { return this._get('/health'); }
}

export const api = new ApiClient();
