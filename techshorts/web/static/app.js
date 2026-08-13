"use strict";

const state = { dashboard: null, filter: "ALL", activeJob: null, toastTimer: null };
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>'"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[char]);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const body = response.headers.get("content-type")?.includes("application/json") ? await response.json() : null;
  if (!response.ok) throw new Error(body?.detail || `Request failed (${response.status})`);
  return body;
}

function toast(message, error = false) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.toggle("is-error", error);
  element.classList.add("is-visible");
  window.clearTimeout(state.toastTimer);
  state.toastTimer = window.setTimeout(() => element.classList.remove("is-visible"), 4200);
}

function formatDate(value, includeTime = true) {
  if (!value) return "Not scheduled";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Invalid date";
  return new Intl.DateTimeFormat(undefined, includeTime ? { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" } : { month: "short", day: "numeric" }).format(date);
}

function statusTone(status) {
  if (["FAILED"].includes(status)) return "failed";
  if (["PUBLISHED", "EXPORTED"].includes(status)) return "complete";
  if (["PAUSED"].includes(status)) return "paused";
  if (!["IDEA", "READY", "SCHEDULED"].includes(status)) return "active";
  return "neutral";
}

function modeCopy(mode) {
  return {
    OFFLINE: ["OFFLINE — NO AUTOMATIC PUBLISHING", "Finished packages are validated and exported locally. Platform dispatch is technically blocked.", "mode-offline"],
    APPROVAL_REQUIRED: ["APPROVAL REQUIRED — OPERATOR GATE ACTIVE", "Assets can render autonomously, but every platform dispatch waits for explicit approval.", "mode-approval"],
    AUTOMATIC: ["AUTOMATIC — SCHEDULED DISPATCH ACTIVE", "Approved platform connections receive validated productions at their scheduled time.", "mode-automatic"],
  }[mode];
}

function renderMode(mode) {
  const [title, description, className] = modeCopy(mode);
  const banner = $("#mode-banner");
  banner.className = `mode-banner ${className}`;
  $("#mode-title").textContent = title;
  $("#mode-description").textContent = description;
  $("#publishing-mode").value = mode;
}

function renderMetrics(metrics) {
  const config = [
    ["jobs_today", "Jobs today", "Local production date", true],
    ["queued", "Queued", "Pre-render stages"],
    ["running", "Running", "Active worker leases"],
    ["awaiting_approval", "Awaiting approval", "Operator decision"],
    ["scheduled", "Scheduled", "Future dispatches"],
    ["failed", "Failed", "Needs intervention"],
  ];
  $("#metrics-grid").innerHTML = config.map(([key, label, detail, primary]) => `<article class="metric-card${primary ? " metric-primary" : ""}"><span>${label}</span><strong>${metrics[key] ?? 0}</strong><small>${detail}</small></article>`).join("");
}

function renderPipeline(pipeline) {
  $$("#pipeline-flow li").forEach((item) => {
    const count = item.dataset.stage.split(",").reduce((sum, stage) => sum + (pipeline[stage] || 0), 0);
    item.classList.toggle("has-jobs", count > 0);
    $("small", item).textContent = `${count} ${count === 1 ? "job" : "jobs"}`;
  });
}

function renderSystems(system) {
  const rows = [
    ["OpenAI", system.openai_configured, system.openai_configured ? "Configured" : "Missing key"],
    ["YouTube", system.youtube_connected, system.youtube_connected ? "Connected" : "Not connected"],
    ["TikTok", system.tiktok_connected, system.tiktok_connected ? "Connected" : "Not connected"],
    ["Worker", system.worker.online, system.worker.online ? "Online" : "Offline"],
    ["FFmpeg", system.media.ffmpeg && system.media.ffprobe, system.media.ffmpeg && system.media.ffprobe ? "Ready" : "Missing"],
  ];
  $("#system-list").innerHTML = rows.map(([label, good, detail]) => `<li class="${good ? "is-good" : "is-bad"}"><span><i></i>${escapeHtml(label)}</span><strong>${escapeHtml(detail)}</strong></li>`).join("");
  $("#next-scheduled").textContent = system.next_scheduled ? formatDate(system.next_scheduled) : "None scheduled";
  $("#style-status").textContent = system.style.loaded ? `Loaded // ${system.style.sha256}` : "Style Bible error";
}

function renderModels(models) {
  $("#model-grid").innerHTML = models.map((route) => `<article class="model-route"><span>${escapeHtml(route.workload)}</span><strong>${escapeHtml(route.model)}</strong><small>${route.reasoning_effort ? `Reasoning: ${escapeHtml(route.reasoning_effort)}` : "Specialized media route"}</small></article>`).join("");
}

function visibleJobs(jobs) {
  if (state.filter === "FAILED") return jobs.filter((job) => job.status === "FAILED");
  if (state.filter === "ACTIVE") return jobs.filter((job) => !["FAILED", "PAUSED", "PUBLISHED", "EXPORTED", "CANCELED"].includes(job.status));
  return jobs;
}

function renderJobs(jobs) {
  const items = visibleJobs(jobs);
  $("#jobs-table").innerHTML = items.length ? items.map((job) => `<tr><td><div class="job-topic"><strong title="${escapeHtml(job.topic)}">${escapeHtml(job.topic)}</strong><small>${escapeHtml(job.category.replaceAll("_", " "))} // ${escapeHtml(job.id.slice(0, 8))}</small></div></td><td><span class="status" data-tone="${statusTone(job.status)}">${escapeHtml(job.status)}</span></td><td>${escapeHtml(formatDate(job.scheduled_for))}</td><td><button type="button" class="inspect-button" data-job-id="${escapeHtml(job.id)}" aria-label="Inspect ${escapeHtml(job.topic)}">→</button></td></tr>`).join("") : `<tr><td colspan="4" class="empty-state">No productions match this view.</td></tr>`;
}

async function refreshDashboard(silent = false) {
  const sync = $("#sync-state");
  try {
    const data = await api("/api/dashboard");
    state.dashboard = data;
    renderMode(data.publishing_mode);
    renderMetrics(data.metrics);
    renderPipeline(data.pipeline);
    renderSystems(data.system);
    renderModels(data.models);
    renderJobs(data.jobs);
    $("#last-updated").textContent = `SYNCED ${formatDate(data.generated_at).toUpperCase()}`;
    sync.classList.remove("is-error");
    $("span", sync).textContent = "Systems synchronized";
  } catch (error) {
    sync.classList.add("is-error");
    $("span", sync).textContent = "Sync interrupted";
    if (!silent) toast(error.message, true);
  }
}

function openDialog(id, trigger) {
  const dialog = $(id);
  dialog.dataset.returnFocus = trigger?.id || "";
  dialog.showModal();
  window.setTimeout(() => $("input, textarea, select, button", dialog)?.focus(), 0);
}

function closeDialog(dialog) {
  dialog.close();
  if (dialog.dataset.returnFocus) document.getElementById(dialog.dataset.returnFocus)?.focus();
}

function detailSection(title, content, className = "detail-copy") {
  return `<section class="detail-section"><h3>${escapeHtml(title)}</h3><div class="${className}">${content}</div></section>`;
}

function renderJobDetail(job) {
  state.activeJob = job;
  $("#job-title").textContent = job.topic;
  $("#job-eyebrow").textContent = `${job.category.replaceAll("_", " ")} // ${job.status} // ${job.progress}%`;
  const hooks = job.hooks.length ? job.hooks.map((hook) => `<article class="hook-item${hook.selected ? " is-selected" : ""}"><strong>#${hook.rank} ${escapeHtml(hook.text)}</strong><small>${escapeHtml(hook.model_judgment || "Model judgment unavailable")}</small></article>`).join("") : `<p class="empty-state">Hooks have not been generated.</p>`;
  const errors = job.errors.length ? job.errors.map((error) => `<article class="error-item"><strong>${escapeHtml(error.code)} // ${escapeHtml(error.stage)}</strong><span>${escapeHtml(error.message)}</span></article>`).join("") : `<p class="empty-state">No error history.</p>`;
  const sources = job.sources.length ? job.sources.map((source) => `<a href="${escapeHtml(source.url)}" target="_blank" rel="noreferrer">${escapeHtml(source.title || source.url)}</a>`).join("<br>") : "No retrieved source records.";
  const youtube = job.youtube_seo || {};
  const tiktok = job.tiktok_seo || {};
  $("#job-detail").innerHTML = `
    <div class="job-hero"><div>${detailSection("Selected hook", escapeHtml(job.selected_hook || "Not selected"))}${detailSection("Narration script", escapeHtml(job.script || "Not written"))}</div>${job.output_video_url ? `<video class="job-video" controls preload="metadata" src="${job.output_video_url}"></video>` : `<div class="detail-section empty-state">Final video is not ready.</div>`}</div>
    ${detailSection("Hook candidates", hooks, "hook-list")}
    <div class="detail-grid">${detailSection("YouTube Shorts", `<strong>${escapeHtml(youtube.title || "Not generated")}</strong><p>${escapeHtml(youtube.description || "")}</p><small>${escapeHtml((youtube.tags || []).join(", "))}</small>`)}${detailSection("TikTok", `<p>${escapeHtml(tiktok.caption || "Not generated")}</p><small>${escapeHtml((tiktok.hashtags || []).join(" "))}</small>`)}</div>
    ${detailSection("Research brief", escapeHtml(job.research_summary || "Not researched"))}
    ${detailSection("Retrieved sources", sources)}
    ${detailSection("Visual prompt", escapeHtml(job.visual_prompt || "Not generated"))}
    ${detailSection("Error history", errors, "error-list")}`;
  const actions = [];
  if (["READY", "SCHEDULED"].includes(job.status) && !job.approved_at) actions.push(["approve", "Approve", "button-primary"]);
  if (!['PAUSED','PUBLISHED','EXPORTED','CANCELED'].includes(job.status)) actions.push(["pause", "Pause", "button-secondary"]);
  if (job.status === "PAUSED") actions.push(["resume", "Resume", "button-primary"]);
  if (job.status === "FAILED") actions.push(["retry", "Retry", "button-primary"]);
  if (job.has_video) actions.push(["export", "Export ZIP", "button-secondary"]);
  if (!["PUBLISHED", "EXPORTED", "CANCELED", "PUBLISHING"].includes(job.status)) actions.push(["cancel", "Cancel", "button-danger"]);
  if (job.export_zip_url) actions.push(["download", "Download package", "button-secondary"]);
  $("#job-actions").innerHTML = actions.map(([action, label, variant]) => action === "download" ? `<a class="button ${variant}" href="${job.export_zip_url}">${label}</a>` : `<button class="button ${variant}" type="button" data-job-action="${action}">${label}</button>`).join("");
}

async function inspectJob(jobId, trigger) {
  openDialog("#job-dialog", trigger);
  try { renderJobDetail(await api(`/api/jobs/${jobId}`)); } catch (error) { toast(error.message, true); closeDialog($("#job-dialog")); }
}

async function jobAction(action) {
  if (!state.activeJob) return;
  if (action === "cancel" && !window.confirm("Cancel this production? Completed external work cannot be recovered.")) return;
  const buttons = $$("#job-actions button");
  buttons.forEach((button) => { button.disabled = true; });
  try {
    const job = await api(`/api/jobs/${state.activeJob.id}/actions/${action}`, { method: "POST" });
    renderJobDetail(job);
    toast(`${action[0].toUpperCase()}${action.slice(1)} complete.`);
    await refreshDashboard(true);
  } catch (error) { toast(error.message, true); }
  finally { buttons.forEach((button) => { button.disabled = false; }); }
}

async function loadStyle(trigger) {
  openDialog("#style-dialog", trigger);
  try {
    const style = await api("/api/style-bible");
    $("#style-content").textContent = `${style.path} // SHA256 ${style.sha256}\n\n${style.content}`;
  } catch (error) { $("#style-content").textContent = error.message; }
}

function bindEvents() {
  $("#open-create").addEventListener("click", (event) => openDialog("#create-dialog", event.currentTarget));
  $("#open-calendar").addEventListener("click", (event) => openDialog("#calendar-dialog", event.currentTarget));
  $("#open-style").addEventListener("click", (event) => loadStyle(event.currentTarget));
  $("#open-style-secondary").addEventListener("click", (event) => loadStyle(event.currentTarget));
  $$(".dialog-close").forEach((button) => button.addEventListener("click", () => closeDialog(button.closest("dialog"))));
  $$("dialog").forEach((dialog) => dialog.addEventListener("click", (event) => { if (event.target === dialog) closeDialog(dialog); }));

  $("#publishing-mode").addEventListener("change", async (event) => {
    const mode = event.target.value;
    if (mode === "AUTOMATIC" && !window.confirm("Enable automatic platform dispatch for due, validated jobs?")) { event.target.value = state.dashboard.publishing_mode; return; }
    event.target.disabled = true;
    try { await api("/api/settings/mode", { method: "PUT", body: JSON.stringify({ mode }) }); renderMode(mode); toast(`Publishing mode changed to ${mode}.`); await refreshDashboard(true); }
    catch (error) { toast(error.message, true); event.target.value = state.dashboard.publishing_mode; }
    finally { event.target.disabled = false; }
  });

  $("#create-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = $("button[type='submit']", event.currentTarget); submit.disabled = true;
    const schedule = $("#create-schedule").value;
    try {
      await api("/api/jobs", { method: "POST", body: JSON.stringify({ topic: $("#create-topic").value.trim(), category: $("#create-category").value, scheduled_for: schedule ? new Date(schedule).toISOString() : null }) });
      event.currentTarget.reset(); closeDialog($("#create-dialog")); toast("Production queued."); await refreshDashboard(true);
    } catch (error) { toast(error.message, true); }
    finally { submit.disabled = false; }
  });

  $("#calendar-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = $("button[type='submit']", event.currentTarget); submit.disabled = true;
    const categories = $$(".categories input:checked").map((input) => input.value);
    if (!categories.length) { toast("Select at least one category.", true); submit.disabled = false; return; }
    const topics = $("#calendar-topics").value.split("\n").map((value) => value.trim()).filter(Boolean);
    try {
      const result = await api("/api/calendar", { method: "POST", body: JSON.stringify({ start_date: $("#calendar-start").value, days: Number($("#calendar-days").value), posts_per_day: Number($("#calendar-posts").value), posting_windows: $("#calendar-windows").value.split(",").map((value) => value.trim()), categories, topics, idempotency_key: crypto.randomUUID() }) });
      closeDialog($("#calendar-dialog")); toast(`${result.count} productions scheduled.`); await refreshDashboard(true);
    } catch (error) { toast(error.message, true); }
    finally { submit.disabled = false; }
  });

  $("#jobs-table").addEventListener("click", (event) => { const button = event.target.closest("[data-job-id]"); if (button) inspectJob(button.dataset.jobId, button); });
  $("#job-actions").addEventListener("click", (event) => { const button = event.target.closest("[data-job-action]"); if (button) jobAction(button.dataset.jobAction); });
  $$(".filter").forEach((button) => button.addEventListener("click", () => { state.filter = button.dataset.filter; $$(".filter").forEach((item) => item.classList.toggle("is-active", item === button)); renderJobs(state.dashboard?.jobs || []); }));
  $("#calendar-start").value = new Date().toISOString().slice(0, 10);
}

document.addEventListener("DOMContentLoaded", () => {
  bindEvents();
  refreshDashboard();
  window.setInterval(() => refreshDashboard(true), 10000);
});
