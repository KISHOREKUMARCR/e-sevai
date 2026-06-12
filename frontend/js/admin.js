/* admin.js — admin console */
$(function () {
  requireRole("admin");

  function go(sec) {
    $(".nav a").removeClass("active");
    $(`.nav a[data-sec='${sec}']`).addClass("active");
    $(".section").removeClass("active");
    $("#sec-" + sec).addClass("active");
  }
  $(".nav a[data-sec]").on("click", function (e) { e.preventDefault(); go($(this).data("sec")); });
  $("#btn-logout, #nav-logout").on("click", function (e) { e.preventDefault(); logout(); });

  /* ---------- me / profile ---------- */
  function loadMe() {
    api("GET", "/api/auth/me").done(u => {
      $("#who-name").text(u.full_name);
      $("#pf-name").val(u.full_name);
      $("#pf-phone").val(u.phone);
    }).fail(() => logout());
  }

  $("#btn-save-profile").on("click", function () {
    const fd = new FormData();
    fd.append("full_name", $("#pf-name").val().trim());
    fd.append("phone", $("#pf-phone").val());
    fd.append("password", $("#pf-pass").val());
    apiForm("PUT", "/api/profile", fd)
      .done(res => { showMsg("#msg", res.message, true); $("#pf-pass").val(""); loadMe(); })
      .fail(xhr => showMsg("#msg", errText(xhr), false));
  });

  /* ---------- stats ---------- */
  function loadStats() {
    api("GET", "/api/admin/stats").done(s => {
      $("#st-clients").text(s.clients);
      $("#st-apps").text(s.applications);
      $("#st-pending").text(s.pending_payments);
      $("#st-amount").text("₹" + s.approved_amount.toFixed(0));
    });
  }

  /* ---------- modules ---------- */
  function loadModules() {
    api("GET", "/api/admin/modules").done(list => {
      const $b = $("#mods-body").empty();
      if (!list.length) return $b.append("<tr><td colspan='5'>No modules. Add one above.</td></tr>");
      list.forEach(m => {
        $b.append(`<tr>
          <td>${esc(m.code)}</td><td>${esc(m.name)}</td><td>${m.fee.toFixed(2)}</td>
          <td><span class="badge ${m.active ? "approved" : "rejected"}">${m.active ? "active" : "inactive"}</span></td>
          <td>
            <button class="btn btn-sm btn-ghost btn-edit-mod" data-mod='${esc(JSON.stringify(m))}'>Edit</button>
            <button class="btn btn-sm btn-red btn-del-mod" data-id="${m.id}">Delete</button>
          </td></tr>`);
      });
    });
  }

  function resetModForm() {
    $("#md-id").val(""); $("#md-code").val(""); $("#md-name").val("");
    $("#md-fee").val(""); $("#md-desc").val(""); $("#md-active").val("true");
    $("#mod-form-title").text("Add module");
  }
  $("#btn-reset-module").on("click", resetModForm);

  $(document).on("click", ".btn-edit-mod", function () {
    const m = JSON.parse($(this).attr("data-mod"));
    $("#md-id").val(m.id); $("#md-code").val(m.code); $("#md-name").val(m.name);
    $("#md-fee").val(m.fee); $("#md-desc").val(m.description);
    $("#md-active").val(String(m.active));
    $("#mod-form-title").text("Edit module: " + m.name);
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  $("#btn-save-module").on("click", function () {
    const payload = {
      code: $("#md-code").val().trim(),
      name: $("#md-name").val().trim(),
      description: $("#md-desc").val(),
      fee: parseFloat($("#md-fee").val() || "0"),
      active: $("#md-active").val() === "true"
    };
    if (!payload.code || !payload.name) return showMsg("#msg", "Code and name are required.", false);
    const id = $("#md-id").val();
    const req = id ? api("PUT", "/api/admin/modules/" + id, payload)
                   : api("POST", "/api/admin/modules", payload);
    req.done(res => { showMsg("#msg", res.message, true); resetModForm(); loadModules(); })
       .fail(xhr => showMsg("#msg", errText(xhr), false));
  });

  $(document).on("click", ".btn-del-mod", function () {
    if (!confirm("Delete this module?")) return;
    api("DELETE", "/api/admin/modules/" + $(this).data("id"))
      .done(res => { showMsg("#msg", res.message, true); loadModules(); })
      .fail(xhr => showMsg("#msg", errText(xhr), false));
  });

  /* ---------- applications list + review ---------- */
  let reviewAppId = null;

  function loadApplications() {
    api("GET", "/api/admin/applications").done(list => {
      const $b = $("#appl-body").empty();
      if (!list.length) return $b.append("<tr><td colspan='8'>No applications yet.</td></tr>");
      list.forEach(a => {
        $b.append(`<tr>
          <td>${a.id}</td><td>${esc(a.user)}</td><td>${esc(a.service)}</td>
          <td>${a.docs}</td><td>${a.created_at}</td>
          <td>${a.payment_status ? `<span class="badge ${a.payment_status}">${a.payment_status}</span>` : "—"}</td>
          <td><span class="badge ${a.status}">${a.status.replace(/_/g, " ")}</span></td>
          <td><button class="btn btn-sm btn-accent btn-review" data-id="${a.id}">Review</button></td></tr>`);
      });
    });
  }

  const FIELD_LABELS = {
    name: "Name", father_name: "Father's name", dob: "Date of birth", gender: "Gender",
    phone: "Phone", aadhaar: "Aadhaar no.", address: "Address", city: "City",
    state: "State", pincode: "PIN code", existing_pan: "Existing PAN", changes: "Requested changes"
  };
  const DOC_LABELS = { aadhaar: "Aadhaar card", photo: "Photo", signature: "Signature", bank_proof: "Bank proof" };

  function openReview(id) {
    reviewAppId = id;
    api("GET", "/api/admin/applications/" + id).done(d => {
      $("#rv-title").text(`Application #${d.id} — ${d.service.name}`);
      $("#rv-sub").html(`Submitted ${esc(d.created_at)} · Status: <span class="badge ${d.status}">${d.status.replace(/_/g, " ")}</span>` +
        (d.remarks ? ` · <span style="color:#A85608">Last message: ${esc(d.remarks)}</span>` : ""));

      // applicant details: account info + form data
      const $kv = $("#rv-details").empty();
      const add = (k, v) => { if (v) $kv.append(`<div class="kv"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div></div>`); };
      add("Account name", d.user.name); add("Email", d.user.email); add("Account phone", d.user.phone);
      Object.keys(FIELD_LABELS).forEach(k => add(FIELD_LABELS[k], d.form_data[k]));

      // documents
      const $docs = $("#rv-docs").empty();
      if (!d.documents.length) $docs.append("<p style='color:var(--muted)'>No documents uploaded.</p>");
      d.documents.forEach(doc => {
        const preview = doc.is_pdf
          ? `<a href="${esc(doc.file_path)}" target="_blank" style="text-decoration:none"><div class="pdf">📄</div></a>`
          : `<img src="${esc(doc.file_path)}" alt="${esc(doc.doc_type)}" class="doc-zoom" data-src="${esc(doc.file_path)}">`;
        $docs.append(`<div class="doc-card">
          <div class="dt">${esc(DOC_LABELS[doc.doc_type] || doc.doc_type)}</div>
          ${preview}
          <div class="meta">${esc(doc.uploaded_at)} · <a href="${esc(doc.file_path)}" target="_blank">open</a></div>
        </div>`);
      });

      // payment block
      const $pay = $("#rv-payment").empty();
      if (!d.payment) {
        $pay.append("<p style='color:var(--muted)'>No payment submitted yet.</p>");
      } else {
        const shot = d.payment.screenshot
          ? `<img class="shot" src="${esc(d.payment.screenshot)}" data-src="${esc(d.payment.screenshot)}" alt="screenshot">` : "no screenshot";
        let act = "";
        if (d.payment.status === "pending")
          act = ` &nbsp; <button class="btn btn-sm btn-green btn-approve" data-id="${d.payment.id}">Approve</button>
                  <button class="btn btn-sm btn-red btn-reject" data-id="${d.payment.id}">Reject</button>`;
        $pay.append(`₹ ${d.payment.amount.toFixed(2)} · <span class="badge ${d.payment.status}">${d.payment.status}</span> &nbsp; ${shot}${act}`);
      }

      // card block
      $("#rv-card").val("");
      $("#rv-card-current").html(d.card
        ? `Current card on file: <a href="${esc(d.card)}" target="_blank">view</a> (uploading again replaces it)` : "");

      go("review");
    }).fail(xhr => showMsg("#msg", errText(xhr), false));
  }

  $(document).on("click", ".btn-review", function () { openReview($(this).data("id")); });
  $("#btn-back-apps").on("click", () => { go("applications"); loadApplications(); });
  $(document).on("click", "img.doc-zoom", function () {
    $("#shot-full").attr("src", $(this).data("src"));
    $("#shot-modal").addClass("open");
  });

  $("#btn-send-remark").on("click", function () {
    const message = $("#rv-remark").val().trim();
    if (!message) return showMsg("#msg", "Type the correction message first.", false);
    api("PUT", `/api/admin/applications/${reviewAppId}/remark`, { message: message })
      .done(res => { showMsg("#msg", res.message, true); $("#rv-remark").val(""); openReview(reviewAppId); })
      .fail(xhr => showMsg("#msg", errText(xhr), false));
  });

  $("#btn-upload-card").on("click", function () {
    const f = $("#rv-card")[0].files[0];
    if (!f) return showMsg("#msg", "Choose the card file (PNG, JPG or PDF) first.", false);
    const fd = new FormData();
    fd.append("card", f);
    const $btn = $(this).prop("disabled", true).text("Uploading…");
    apiForm("POST", `/api/admin/applications/${reviewAppId}/card`, fd)
      .done(res => { showMsg("#msg", res.message, true); openReview(reviewAppId); loadApplications(); loadStats(); })
      .fail(xhr => showMsg("#msg", errText(xhr), false))
      .always(() => $btn.prop("disabled", false).text("Upload card & complete"));
  });

  /* ---------- payments ---------- */
  function shotCell(p) {
    return p.screenshot
      ? `<img class="shot" src="${esc(p.screenshot)}" alt="screenshot" data-src="${esc(p.screenshot)}">`
      : "<span style='color:var(--muted)'>none</span>";
  }

  function actionCell(p) {
    if (p.status !== "pending")
      return `<button class="btn btn-sm btn-ghost btn-review" data-id="${p.application_id}">Review</button>`;
    return `<button class="btn btn-sm btn-green btn-approve" data-id="${p.id}" data-app="${p.application_id}">Approve</button>
            <button class="btn btn-sm btn-red btn-reject" data-id="${p.id}">Reject</button>`;
  }

  function loadPayments() {
    api("GET", "/api/admin/payments").done(list => {
      const $all = $("#pays-body").empty();
      const $pend = $("#pending-body").empty();
      if (!list.length) $all.append("<tr><td colspan='9'>No payments yet.</td></tr>");
      let pendingCount = 0;
      list.forEach(p => {
        $all.append(`<tr>
          <td>${p.id}</td><td>${esc(p.user)}<br><small style="color:var(--muted)">${esc(p.email)}</small></td>
          <td>${esc(p.service)}</td><td>${p.amount.toFixed(2)}</td><td>${esc(p.method)}</td>
          <td>${p.created_at}</td><td>${shotCell(p)}</td>
          <td><span class="badge ${p.status}">${p.status}</span></td>
          <td>${actionCell(p)}</td></tr>`);
        if (p.status === "pending") {
          pendingCount++;
          $pend.append(`<tr>
            <td>${p.id}</td><td>${esc(p.user)}</td><td>${esc(p.service)}</td>
            <td>${p.amount.toFixed(2)}</td><td>${shotCell(p)}</td>
            <td>${actionCell(p)}</td></tr>`);
        }
      });
      if (!pendingCount) $pend.append("<tr><td colspan='6'>Nothing pending.</td></tr>");
    });
  }

  $(document).on("click", "img.shot", function () {
    $("#shot-full").attr("src", $(this).data("src"));
    $("#shot-modal").addClass("open");
  });

  $(document).on("click", ".btn-approve, .btn-reject", function () {
    const action = $(this).hasClass("btn-approve") ? "approve" : "reject";
    const appId = $(this).data("app");
    if (!confirm(action === "approve" ? "Approve this payment?" : "Reject this payment?")) return;
    api("PUT", `/api/admin/payments/${$(this).data("id")}/${action}`)
      .done(res => {
        showMsg("#msg", res.message, true);
        loadPayments(); loadStats(); loadApplications();
        // after approval, take the admin straight to the review screen
        if (action === "approve") openReview(appId || reviewAppId);
      })
      .fail(xhr => showMsg("#msg", errText(xhr), false));
  });

  /* ---------- init ---------- */
  loadMe(); loadStats(); loadModules(); loadPayments(); loadApplications();
  setInterval(() => { loadPayments(); loadStats(); }, 30000); // light auto-refresh
});
