/* common.js — shared AJAX helpers (jQuery) */
const API = "";   // same origin

function token()      { return localStorage.getItem("token"); }
function role()       { return localStorage.getItem("role"); }
function saveAuth(t, r, u) {
  localStorage.setItem("token", t);
  localStorage.setItem("role", r);
  localStorage.setItem("user", JSON.stringify(u));
}
function logout() { localStorage.clear(); window.location.href = "/"; }

/* JSON request */
function api(method, url, data) {
  return $.ajax({
    url: API + url,
    method: method,
    contentType: "application/json",
    data: data ? JSON.stringify(data) : undefined,
    headers: token() ? { Authorization: "Bearer " + token() } : {}
  });
}

/* multipart (file upload) request */
function apiForm(method, url, formData) {
  return $.ajax({
    url: API + url,
    method: method,
    data: formData,
    processData: false,
    contentType: false,
    headers: token() ? { Authorization: "Bearer " + token() } : {}
  });
}

function showMsg(sel, text, ok) {
  $(sel).removeClass("ok err").addClass(ok ? "ok" : "err").text(text).show();
  setTimeout(() => $(sel).fadeOut(300), 5000);
}

function errText(xhr) {
  try { return JSON.parse(xhr.responseText).detail || "Something went wrong."; }
  catch (e) { return "Server not reachable. Is the backend running?"; }
}

/* guard: redirect to login if not authenticated; or wrong role */
function requireRole(r) {
  if (!token()) { window.location.href = "/"; return; }
  if (role() !== r) { window.location.href = role() === "admin" ? "/admin" : "/client"; }
}

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g,
    c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
