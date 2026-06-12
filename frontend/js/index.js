/* index.js — login & registration */
$(function () {
  // already logged in? go to dashboard
  if (token()) window.location.href = role() === "admin" ? "/admin" : "/client";

  $("#tab-login").on("click", function () {
    $(this).addClass("active"); $("#tab-register").removeClass("active");
    $("#pane-login").show(); $("#pane-register").hide();
  });
  $("#tab-register").on("click", function () {
    $(this).addClass("active"); $("#tab-login").removeClass("active");
    $("#pane-register").show(); $("#pane-login").hide();
  });

  $("#btn-login").on("click", function () {
    const email = $("#li-email").val().trim(), pass = $("#li-pass").val();
    if (!email || !pass) return showMsg("#msg", "Enter email and password.", false);
    api("POST", "/api/auth/login", { email: email, password: pass })
      .done(res => {
        saveAuth(res.token, res.role, res.user);
        window.location.href = res.role === "admin" ? "/admin" : "/client";
      })
      .fail(xhr => showMsg("#msg", errText(xhr), false));
  });

  $("#li-pass").on("keypress", e => { if (e.which === 13) $("#btn-login").click(); });

  $("#btn-register").on("click", function () {
    const name = $("#rg-name").val().trim(), email = $("#rg-email").val().trim();
    const p1 = $("#rg-pass").val(), p2 = $("#rg-pass2").val();
    if (!name || !email || !p1) return showMsg("#msg", "Fill in all fields.", false);
    if (p1 !== p2) return showMsg("#msg", "Passwords do not match.", false);
    api("POST", "/api/auth/register", { full_name: name, email: email, password: p1 })
      .done(res => {
        showMsg("#msg", res.message, true);
        $("#tab-login").click();
        $("#li-email").val(email);
      })
      .fail(xhr => showMsg("#msg", errText(xhr), false));
  });
});
