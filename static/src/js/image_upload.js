// Deck/card editor: "Enviar imagem / Upload image" file inputs
// (data-rg-upload="<url input id>") POST to /my/images/upload and
// fill the target URL field with the returned /rg-images/ URL.
// The editor form also carries the file field (multipart) on Save
// as a server-side fallback, so on success the file input is
// cleared here to avoid a duplicate upload/registry on Save.
(function () {
    "use strict";
    function csrfToken(input) {
        var form = input.form;
        var token = form
            ? form.querySelector('input[name="csrf_token"]') : null;
        if (!token) {
            token = document.querySelector(
                'input[name="csrf_token"]');
        }
        return token ? token.value : "";
    }
    function bind(input) {
        if (input.dataset.rgBound) { return; }
        input.dataset.rgBound = "1";
        input.addEventListener("change", function () {
            var file = input.files && input.files[0];
            if (!file) { return; }
            // Target inside the same form first: deck and card
            // editors both use id/name "url".
            var target = null;
            if (input.form) {
                target = input.form.querySelector(
                    'input[name="url"]');
            }
            if (!target) {
                target = document.getElementById(
                    input.getAttribute("data-rg-upload"));
            }
            var status = input.parentElement.querySelector(
                ".rg-upload-status");
            var form = new FormData();
            form.append("image_file", file);
            form.append("csrf_token", csrfToken(input));
            input.disabled = true;
            if (status) { status.textContent = "A enviar… / Uploading…"; }
            fetch("/my/images/upload", {
                method: "POST", body: form, credentials: "same-origin"
            }).then(function (resp) {
                return resp.text().then(function (text) {
                    var data = null;
                    try { data = JSON.parse(text); } catch (e) {}
                    return {ok: resp.ok, status: resp.status,
                            data: data};
                });
            }).then(function (result) {
                input.disabled = false;
                if (result.ok && result.data && result.data.url) {
                    if (target) {
                        target.value = result.data.url;
                        target.dispatchEvent(new Event("change",
                            {bubbles: true}));
                    }
                    // Already uploaded+registered: keep the Save
                    // multipart fallback from uploading it again.
                    input.value = "";
                    if (status) {
                        status.textContent = "Imagem enviada. / "
                            + "Image uploaded.";
                    }
                } else if (status) {
                    status.textContent = ((result.data
                        && result.data.error) || "Erro / Error")
                        + " (" + result.status + "). "
                        + "Guarda o baralho para tentar outra vez. / "
                        + "Save the deck to retry.";
                }
            }).catch(function () {
                input.disabled = false;
                if (status) {
                    status.textContent = "Erro / Error. "
                        + "Guarda o baralho para tentar outra vez. / "
                        + "Save the deck to retry.";
                }
            });
        });
    }
    function init() {
        document.querySelectorAll("input[data-rg-upload]")
            .forEach(bind);
    }
    // The frontend bundle may run after DOMContentLoaded; bind
    // immediately in that case instead of never binding.
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
