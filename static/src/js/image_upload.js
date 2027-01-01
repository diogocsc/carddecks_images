// Deck/card editor: "Enviar imagem / Upload image" file inputs
// (data-rg-upload="<url input id>") POST to /my/images/upload and
// fill the target URL field with the returned /rg-images/ URL.
(function () {
    "use strict";
    function csrfToken() {
        var input = document.querySelector('input[name="csrf_token"]');
        return input ? input.value : "";
    }
    function bind(input) {
        input.addEventListener("change", function () {
            var file = input.files && input.files[0];
            if (!file) { return; }
            var target = document.getElementById(
                input.getAttribute("data-rg-upload"));
            var status = input.parentElement.querySelector(
                ".rg-upload-status");
            var form = new FormData();
            form.append("image_file", file);
            form.append("csrf_token", csrfToken());
            input.disabled = true;
            if (status) { status.textContent = "A enviar… / Uploading…"; }
            fetch("/my/images/upload", {
                method: "POST", body: form, credentials: "same-origin"
            }).then(function (resp) {
                return resp.json().then(function (data) {
                    return {ok: resp.ok, data: data};
                });
            }).then(function (result) {
                input.disabled = false;
                if (result.ok && result.data.url) {
                    if (target) {
                        target.value = result.data.url;
                        target.dispatchEvent(new Event("change",
                            {bubbles: true}));
                    }
                    if (status) {
                        status.textContent = "Imagem enviada. / "
                            + "Image uploaded.";
                    }
                } else if (status) {
                    status.textContent = (result.data
                        && result.data.error) || "Erro / Error";
                }
            }).catch(function () {
                input.disabled = false;
                if (status) { status.textContent = "Erro / Error"; }
            });
        });
    }
    document.addEventListener("DOMContentLoaded", function () {
        document.querySelectorAll("input[data-rg-upload]")
            .forEach(bind);
    });
})();
