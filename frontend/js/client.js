/* client.js — citizen dashboard */
$(function () {
  requireRole("client");

  let me = null;
  let modules = [];
  let currentModule = null;   // module being applied for
  let payCtx = null;          // {application_id, fee, service}

  /* ---------- navigation ---------- */
  function go(sec) {
    $(".nav a").removeClass("active");
    $(`.nav a[data-sec='${sec}']`).addClass("active");
    $(".section").removeClass("active");
    $("#sec-" + sec).addClass("active");
  }
  $(".nav a[data-sec]").on("click", function (e) { e.preventDefault(); go($(this).data("sec")); });
  $("#btn-logout, #nav-logout").on("click", function (e) { e.preventDefault(); logout(); });

  /* ---------- load me + modules + apps ---------- */
  function loadMe() {
    api("GET", "/api/auth/me").done(u => {
      me = u;
      $("#who-name").text(u.full_name);
      $("#pf-name").val(u.full_name); $("#pf-father").val(u.father_name);
      $("#pf-dob").val(u.dob); $("#pf-gender").val(u.gender);
      $("#pf-phone").val(u.phone); $("#pf-aadhaar").val(u.aadhaar);
      $("#pf-address").val(u.address); $("#pf-city").val(u.city);
      $("#pf-state").val(u.state); $("#pf-pincode").val(u.pincode);
      if (u.photo_path) $("#pf-photo-prev").attr("src", u.photo_path).show();
      else $("#pf-photo-prev").hide();
    }).fail(() => logout());
  }

  function loadModules() {
    api("GET", "/api/modules").done(list => {
      modules = list;
      const $g = $("#svc-grid").empty();
      if (!list.length) $g.append("<p>No services are available right now. Please check back later.</p>");
      list.forEach(m => {
        $g.append(`
          <div class="svc">
            <h3>${esc(m.name)}</h3>
            <p>${esc(m.description)}</p>
            <div class="fee">₹ ${m.fee.toFixed(2)}</div>
            <button class="btn btn-accent btn-apply" data-id="${m.id}">Apply now</button>
          </div>`);
      });
    });
  }

  function loadApps() {
    api("GET", "/api/applications/my").done(list => {
      const $b = $("#apps-body").empty();
      if (!list.length) return $b.append("<tr><td colspan='7'>No applications yet.</td></tr>");
      list.forEach(a => {
        let action = "—";
        if (a.status === "payment_pending")
          action = `<button class="btn btn-sm btn-green btn-paynow" data-id="${a.id}" data-fee="${a.fee}" data-svc="${esc(a.service)}">Pay now</button>`;
        else if (a.status === "needs_correction")
          action = `<button class="btn btn-sm btn-accent btn-reupload" data-id="${a.id}" data-remark="${esc(a.remarks || "")}">Re-upload</button>`;
        else if (a.status === "completed" && a.card)
          action = `<a class="btn btn-sm btn-green" href="${esc(a.card)}" target="_blank" download>Download card</a>`;
        const remark = a.remarks
          ? `<span style="font-size:13px;color:#A85608">${esc(a.remarks)}</span>` : "—";
        $b.append(`<tr>
          <td>${a.id}</td><td>${esc(a.service)}</td><td>${a.fee.toFixed(2)}</td>
          <td>${a.created_at}</td>
          <td><span class="badge ${a.status}">${a.status.replace(/_/g, " ")}</span></td>
          <td>${remark}</td>
          <td>${action}</td></tr>`);
      });
    });
  }

  /* ---------- profile save ---------- */
  $("#pf-photo").on("change", function () {
    const f = this.files[0];
    if (f) $("#pf-photo-prev").attr("src", URL.createObjectURL(f)).show();
  });

  $("#btn-save-profile").on("click", function () {
    if (!$("#pf-name").val().trim()) return showMsg("#msg", "Full name is required.", false);
    const fd = new FormData();
    fd.append("full_name", $("#pf-name").val().trim());
    fd.append("phone", $("#pf-phone").val()); fd.append("dob", $("#pf-dob").val());
    fd.append("gender", $("#pf-gender").val()); fd.append("father_name", $("#pf-father").val());
    fd.append("aadhaar", $("#pf-aadhaar").val()); fd.append("address", $("#pf-address").val());
    fd.append("city", $("#pf-city").val()); fd.append("state", $("#pf-state").val());
    fd.append("pincode", $("#pf-pincode").val()); fd.append("password", $("#pf-pass").val());
    const photo = $("#pf-photo")[0].files[0];
    if (photo) fd.append("photo", photo);
    apiForm("PUT", "/api/profile", fd)
      .done(res => { showMsg("#msg", res.message, true); $("#pf-pass").val(""); loadMe(); })
      .fail(xhr => showMsg("#msg", errText(xhr), false));
  });

  /* ---------- apply flow ---------- */
  $(document).on("click", ".btn-apply", function () {
    currentModule = modules.find(m => m.id === $(this).data("id"));
    if (!currentModule) return;
    $("#apply-title").text(currentModule.name);
    $("#apply-sub").text(`Service fee: ₹ ${currentModule.fee.toFixed(2)} — payable after submitting this form.`);
    $("#ap-pan-wrap").toggle(currentModule.code === "pan_update");
    // prefill from profile
    $("#ap-name").val(me.full_name); $("#ap-father").val(me.father_name);
    $("#ap-dob").val(me.dob); $("#ap-gender").val(me.gender);
    $("#ap-phone").val(me.phone); $("#ap-aadhaar").val(me.aadhaar);
    $("#ap-address").val(me.address); $("#ap-city").val(me.city);
    $("#ap-state").val(me.state); $("#ap-pincode").val(me.pincode);
    go("apply");
    $("#sec-apply").addClass("active");
  });

  $("#btn-cancel-app").on("click", () => go("services"));

  $("#btn-submit-app").on("click", function () {
    if (!$("#ap-name").val().trim() || !$("#ap-dob").val() || !$("#ap-phone").val().trim() || !$("#ap-address").val().trim())
      return showMsg("#msg", "Please fill all required fields (marked *).", false);
    if (currentModule.code === "pan_update" && !$("#ap-pan").val().trim())
      return showMsg("#msg", "Existing PAN number is required for updation.", false);
    const aadhaarDoc = $("#ap-doc-aadhaar")[0].files[0];
    const photoDoc = $("#ap-doc-photo")[0].files[0];
    if (!aadhaarDoc) return showMsg("#msg", "Please upload your Aadhaar card.", false);
    if (!photoDoc) return showMsg("#msg", "Please upload your passport-size photo.", false);
    const form_data = {
      name: $("#ap-name").val(), father_name: $("#ap-father").val(),
      dob: $("#ap-dob").val(), gender: $("#ap-gender").val(),
      phone: $("#ap-phone").val(), aadhaar: $("#ap-aadhaar").val(),
      address: $("#ap-address").val(), city: $("#ap-city").val(),
      state: $("#ap-state").val(), pincode: $("#ap-pincode").val(),
      existing_pan: $("#ap-pan").val().toUpperCase(), changes: $("#ap-changes").val()
    };
    const fd = new FormData();
    fd.append("module_id", currentModule.id);
    fd.append("form_data", JSON.stringify(form_data));
    fd.append("aadhaar", aadhaarDoc);
    fd.append("photo", photoDoc);
    const sig = $("#ap-doc-signature")[0].files[0];
    const bank = $("#ap-doc-bank")[0].files[0];
    if (sig) fd.append("signature", sig);
    if (bank) fd.append("bank_proof", bank);
    const $btn = $(this).prop("disabled", true).text("Submitting…");
    apiForm("POST", "/api/applications", fd)
      .done(res => {
        showMsg("#msg", res.message, true);
        $("#ap-doc-aadhaar,#ap-doc-photo,#ap-doc-signature,#ap-doc-bank").val("");
        loadApps();
        openPayModal(res.application_id, res.fee, res.service);
      })
      .fail(xhr => showMsg("#msg", errText(xhr), false))
      .always(() => $btn.prop("disabled", false).text("Submit & proceed to payment"));
  });

  /* ---------- re-upload after admin correction ---------- */
  let reupAppId = null;
  $(document).on("click", ".btn-reupload", function () {
    reupAppId = $(this).data("id");
    $("#reup-remark").text("Admin says: " + ($(this).data("remark") || ""));
    $("#re-aadhaar,#re-photo,#re-signature,#re-bank").val("");
    $("#reup-modal").addClass("open");
  });
  $("#btn-reup-close").on("click", () => $("#reup-modal").removeClass("open"));

  $("#btn-reup-send").on("click", function () {
    const fd = new FormData();
    let any = false;
    [["aadhaar", "#re-aadhaar"], ["photo", "#re-photo"],
     ["signature", "#re-signature"], ["bank_proof", "#re-bank"]].forEach(([k, sel]) => {
      const f = $(sel)[0].files[0];
      if (f) { fd.append(k, f); any = true; }
    });
    if (!any) return showMsg("#reup-msg", "Choose at least one file to upload.", false);
    const $btn = $(this).prop("disabled", true).text("Uploading…");
    apiForm("POST", `/api/applications/${reupAppId}/reupload`, fd)
      .done(res => { $("#reup-modal").removeClass("open"); showMsg("#msg", res.message, true); loadApps(); })
      .fail(xhr => showMsg("#reup-msg", errText(xhr), false))
      .always(() => $btn.prop("disabled", false).text("Submit re-uploaded documents"));
  });

  /* ---------- payment modal ---------- */
  function openPayModal(appId, fee, service) {
    payCtx = { application_id: appId, fee: fee, service: service };
    $("#pay-service").text(service + " — Application #" + appId);
    $("#pay-amount").text(fee.toFixed(2));
    $("#pay-shot").val("");
    $("#pay-modal").addClass("open");
  }

  $(document).on("click", ".btn-paynow", function () {
    openPayModal($(this).data("id"), parseFloat($(this).data("fee")), $(this).data("svc"));
  });

  $("#btn-pay-close").on("click", () => $("#pay-modal").removeClass("open"));

  $("#btn-pay-ok").on("click", function () {
    if (!payCtx) return;
    const fd = new FormData();
    fd.append("application_id", payCtx.application_id);
    const shot = $("#pay-shot")[0].files[0];
    if (!shot) return showMsg("#pay-msg", "Please upload your payment screenshot so the admin can verify it.", false);
    fd.append("screenshot", shot);
    const $btn = $(this).prop("disabled", true).text("Submitting…");
    apiForm("POST", "/api/payments", fd)
      .done(res => {
        $("#pay-modal").removeClass("open");
        showMsg("#msg", res.message, true);
        loadApps();
        go("applications");
      })
      .fail(xhr => showMsg("#pay-msg", errText(xhr), false))
      .always(() => $btn.prop("disabled", false).text("OK — Payment Done"));
  });

  /* ---------- init ---------- */
  loadMe(); loadModules(); loadApps();
});
