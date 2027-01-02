// Fabric.js drawing editor for deck-cover / card images.
//
// The panel is rendered by carddecks_images.rg_draw_editor before
// the upload zone in the deck/card editors. Saving exports the
// canvas as PNG and POSTs it to the existing /my/images/upload
// route, so the drawing is committed to the
// relationalgames_images repo under users/<uid>/, registered in
// carddecks.image.upload and counted against the per-user quota
// exactly like an uploaded file. The returned /rg-images/ URL
// fills the form's url field; the user then saves the deck/card
// as usual.
(function () {
    "use strict";

    var CANVAS_W = 630;   // card ratio 63x88, exported PNG size
    var CANVAS_H = 880;
    var UNDO_LIMIT = 30;

    function langEn() {
        return (document.documentElement.lang || "")
            .toLowerCase().indexOf("en") === 0;
    }
    function msg(pt, en) { return langEn() ? en : pt; }

    function csrfToken(root) {
        var form = root.closest ? root.closest("form") : null;
        var token = form
            ? form.querySelector('input[name="csrf_token"]') : null;
        if (!token) {
            token = document.querySelector(
                'input[name="csrf_token"]');
        }
        return token ? token.value : "";
    }

    function urlInput(root) {
        var form = root.closest ? root.closest("form") : null;
        return form ? form.querySelector('input[name="url"]') : null;
    }

    function initEditor(root) {
        if (root.dataset.rgDrawBound) { return; }
        root.dataset.rgDrawBound = "1";

        var toggle = root.querySelector(".rg-draw-toggle");
        var panel = root.querySelector(".rg-draw-panel");
        var status = root.querySelector(".rg-draw-status");
        var colorInput = root.querySelector(".rg-draw-color");
        var bgInput = root.querySelector(".rg-draw-bg");
        var transparentInput =
            root.querySelector(".rg-draw-transparent");
        var widthInput = root.querySelector(".rg-draw-width");
        var fontSizeInput =
            root.querySelector(".rg-draw-font-size");
        var fontSizeValue =
            root.querySelector(".rg-draw-font-size-value");
        var canvas = null;
        var tool = "pencil";
        var undoStack = [];
        var restoring = false;
        var shapeStart = null;
        var shapeObj = null;

        function setStatus(text) {
            if (status) { status.textContent = text; }
        }

        function isShape(obj) {
            return obj && (obj.type === "rect"
                || obj.type === "circle"
                || obj.type === "triangle");
        }
        function shapeFill() {
            // Transparent fill: outline only, the background or
            // the image underneath shows through the shape.
            // rgba(0,0,0,0) rather than the "transparent" keyword:
            // Fabric/canvas always honour the alpha form.
            return (transparentInput && transparentInput.checked)
                ? "rgba(0,0,0,0)" : colorInput.value;
        }
        function isTransparentFill(fill) {
            return !fill || fill === "transparent"
                || fill === "rgba(0,0,0,0)";
        }

        function fontSize() {
            var size = fontSizeInput
                ? parseInt(fontSizeInput.value, 10) : 48;
            return Math.min(160, Math.max(12, size || 48));
        }
        function showFontSize(size) {
            if (fontSizeInput) { fontSizeInput.value = size; }
            if (fontSizeValue) {
                fontSizeValue.textContent = size;
            }
        }

        function snapshot() {
            if (!canvas || restoring) { return; }
            undoStack.push(JSON.stringify(canvas.toJSON()));
            if (undoStack.length > UNDO_LIMIT) {
                undoStack.shift();
            }
        }

        function applyBrush() {
            if (!canvas) { return; }
            canvas.isDrawingMode = (tool === "pencil");
            if (canvas.freeDrawingBrush) {
                canvas.freeDrawingBrush.color = colorInput.value;
                canvas.freeDrawingBrush.width =
                    parseInt(widthInput.value, 10) || 5;
            }
            canvas.selection = (tool === "select");
            canvas.forEachObject(function (obj) {
                obj.selectable = (tool === "select");
                obj.evented = (tool === "select" || tool === "text");
            });
            canvas.renderAll();
        }

        function setTool(next) {
            tool = next;
            root.querySelectorAll(".rg-draw-tool").forEach(
                function (btn) {
                    btn.classList.toggle(
                        "active",
                        btn.getAttribute("data-tool") === next);
                });
            applyBrush();
        }

        function fitToWrap() {
            var wrap = root.querySelector(".rg-draw-canvas-wrap");
            var w = Math.min(wrap.clientWidth || 420, 420);
            canvas.setDimensions(
                {width: w, height: Math.round(w * CANVAS_H / CANVAS_W)},
                {cssOnly: true});
            canvas.setDimensions(
                {width: CANVAS_W, height: CANVAS_H},
                {backstoreOnly: true});
            canvas.calcOffset();
        }

        function loadExistingImage() {
            // Start from the current cover/card image when it is
            // one of ours (same-origin /rg-images/ proxy): an
            // external image would taint the canvas and block the
            // PNG export, so those start from a blank canvas.
            var input = urlInput(root);
            var url = input ? (input.value || "").trim() : "";
            if (!url || url.indexOf("/rg-images/") !== 0) { return; }
            window.fabric.Image.fromURL(url, function (img) {
                if (!img || !img.width) { return; }
                var scale = Math.max(CANVAS_W / img.width,
                                     CANVAS_H / img.height);
                img.set({
                    left: (CANVAS_W - img.width * scale) / 2,
                    top: (CANVAS_H - img.height * scale) / 2,
                    scaleX: scale, scaleY: scale,
                    selectable: false, evented: false
                });
                canvas.add(img);
                canvas.sendToBack(img);
                canvas.renderAll();
                snapshot();
            }, {crossOrigin: "anonymous"});
        }

        function createCanvas() {
            canvas = new window.fabric.Canvas(
                root.querySelector(".rg-draw-canvas"), {
                    backgroundColor: bgInput.value,
                    preserveObjectStacking: true
                });
            fitToWrap();
            window.addEventListener("resize", fitToWrap);

            canvas.on("object:added", snapshot);
            canvas.on("object:modified", snapshot);
            canvas.on("object:removed", snapshot);
            canvas.on("path:created", snapshot);
            // Keep the transparent-fill checkbox in sync with the
            // selected shape, so it shows that shape's real state.
            function syncTransparent() {
                var active = canvas.getActiveObject();
                if (transparentInput && isShape(active)) {
                    transparentInput.checked =
                        isTransparentFill(active.fill);
                }
                if (active && active.type === "i-text") {
                    // Corner-dragging scales the object instead of
                    // changing fontSize; show the effective size.
                    showFontSize(Math.round(
                        (active.fontSize || 48)
                        * (active.scaleY || 1)));
                }
            }
            canvas.on("selection:created", syncTransparent);
            canvas.on("selection:updated", syncTransparent);

            canvas.on("mouse:down", function (opt) {
                if (tool === "select" || tool === "pencil") {
                    return;
                }
                var p = canvas.getPointer(opt.e);
                if (tool === "text") {
                    var text = new window.fabric.IText(
                        msg("Texto", "Text"), {
                            left: p.x, top: p.y,
                            fill: colorInput.value,
                            fontSize: fontSize(),
                            fontFamily: "sans-serif"
                        });
                    canvas.add(text);
                    setTool("select");
                    canvas.setActiveObject(text);
                    text.enterEditing();
                    text.selectAll();
                    return;
                }
                shapeStart = p;
                var common = {
                    left: p.x, top: p.y,
                    fill: shapeFill(),
                    stroke: colorInput.value,
                    strokeWidth: parseInt(widthInput.value, 10) || 5,
                    selectable: false, evented: false
                };
                if (tool === "rect") {
                    shapeObj = new window.fabric.Rect(
                        Object.assign(common, {width: 1, height: 1}));
                } else if (tool === "circle") {
                    shapeObj = new window.fabric.Circle(
                        Object.assign(common, {radius: 1}));
                } else if (tool === "triangle") {
                    shapeObj = new window.fabric.Triangle(
                        Object.assign(common, {width: 1, height: 1}));
                } else if (tool === "line") {
                    shapeObj = new window.fabric.Line(
                        [p.x, p.y, p.x, p.y],
                        Object.assign(common, {fill: null}));
                }
                if (shapeObj) { canvas.add(shapeObj); }
            });

            canvas.on("mouse:move", function (opt) {
                if (!shapeObj || !shapeStart) { return; }
                var p = canvas.getPointer(opt.e);
                var w = Math.abs(p.x - shapeStart.x);
                var h = Math.abs(p.y - shapeStart.y);
                shapeObj.set({
                    left: Math.min(p.x, shapeStart.x),
                    top: Math.min(p.y, shapeStart.y)
                });
                if (tool === "circle") {
                    shapeObj.set({radius: Math.max(w, h) / 2});
                } else if (tool === "line") {
                    shapeObj.set({x2: p.x, y2: p.y});
                } else {
                    shapeObj.set({width: w, height: h});
                }
                // Re-apply on every move: the checkbox state at
                // draw time decides, nothing may repaint the
                // inside with the selected colour meanwhile.
                if (isShape(shapeObj)) {
                    shapeObj.set("fill", shapeFill());
                }
                canvas.renderAll();
            });

            canvas.on("mouse:up", function () {
                if (shapeObj) {
                    if (isShape(shapeObj)) {
                        shapeObj.set("fill", shapeFill());
                    }
                    shapeObj.setCoords();
                    canvas.renderAll();
                    shapeObj = null;
                    shapeStart = null;
                    snapshot();
                }
            });

            applyBrush();
            snapshot();
            loadExistingImage();
        }

        toggle.addEventListener("click", function () {
            var opening = panel.hidden;
            panel.hidden = !opening;
            if (opening && !canvas) {
                if (!window.fabric) {
                    setStatus(msg(
                        "Editor de desenho não carregou. Recarrega a página.",
                        "Drawing editor did not load. Reload the page."));
                    return;
                }
                // Canvas must be visible to size correctly.
                createCanvas();
            } else if (opening && canvas) {
                fitToWrap();
            }
        });

        root.querySelectorAll(".rg-draw-tool").forEach(
            function (btn) {
                btn.addEventListener("click", function () {
                    setTool(btn.getAttribute("data-tool"));
                });
            });
        colorInput.addEventListener("input", function () {
            applyBrush();
            var active = canvas && canvas.getActiveObject();
            if (!active) { return; }
            if (active.type === "i-text") {
                active.set("fill", colorInput.value);
            } else if (isShape(active)) {
                // Colour is the outline; the inside follows it
                // only when the fill is not transparent.
                active.set("stroke", colorInput.value);
                if (!transparentInput || !transparentInput.checked) {
                    active.set("fill", colorInput.value);
                }
            } else if (active.type === "line"
                    || active.type === "path") {
                active.set("stroke", colorInput.value);
            } else {
                return;
            }
            canvas.renderAll();
        });
        if (transparentInput) {
            transparentInput.addEventListener("change", function () {
                var active = canvas && canvas.getActiveObject();
                if (isShape(active)) {
                    active.set("fill", shapeFill());
                    canvas.renderAll();
                    snapshot();
                }
            });
        }
        widthInput.addEventListener("input", applyBrush);
        if (fontSizeInput) {
            fontSizeInput.addEventListener("input", function () {
                var size = fontSize();
                showFontSize(size);
                var active = canvas && canvas.getActiveObject();
                if (active && active.type === "i-text") {
                    // Set the real font size (and clear any corner
                    // scaling) so the slider value is what exports.
                    active.set({
                        fontSize: size, scaleX: 1, scaleY: 1
                    });
                    active.setCoords();
                    canvas.renderAll();
                }
            });
            fontSizeInput.addEventListener("change", function () {
                var active = canvas && canvas.getActiveObject();
                if (active && active.type === "i-text") {
                    snapshot();
                }
            });
        }
        bgInput.addEventListener("input", function () {
            if (canvas) {
                canvas.setBackgroundColor(
                    bgInput.value, canvas.renderAll.bind(canvas));
            }
        });

        root.querySelector(".rg-draw-undo")
            .addEventListener("click", function () {
                if (!canvas || undoStack.length < 2) { return; }
                undoStack.pop();  // current state
                var prev = undoStack[undoStack.length - 1];
                restoring = true;
                canvas.loadFromJSON(prev, function () {
                    restoring = false;
                    canvas.renderAll();
                    applyBrush();
                });
            });

        root.querySelector(".rg-draw-delete")
            .addEventListener("click", function () {
                var active = canvas && canvas.getActiveObject();
                if (active) {
                    canvas.remove(active);
                    canvas.discardActiveObject();
                    canvas.renderAll();
                }
            });

        root.querySelector(".rg-draw-clear")
            .addEventListener("click", function () {
                if (!canvas) { return; }
                canvas.clear();
                canvas.setBackgroundColor(
                    bgInput.value, canvas.renderAll.bind(canvas));
                snapshot();
            });

        root.querySelector(".rg-draw-save")
            .addEventListener("click", function () {
                if (!canvas) { return; }
                var btn = this;
                canvas.discardActiveObject();
                canvas.renderAll();
                var dataUrl;
                try {
                    dataUrl = canvas.toDataURL({
                        format: "png", multiplier: 1});
                } catch (e) {
                    setStatus(msg(
                        "Não foi possível exportar o desenho.",
                        "Could not export the drawing."));
                    return;
                }
                var blob = dataUrlToBlob(dataUrl);
                var form = new FormData();
                form.append("image_file", blob, "desenho.png");
                form.append("csrf_token", csrfToken(root));
                btn.disabled = true;
                setStatus(msg("A guardar desenho…",
                              "Saving drawing…"));
                fetch("/my/images/upload", {
                    method: "POST", body: form,
                    credentials: "same-origin"
                }).then(function (resp) {
                    return resp.text().then(function (text) {
                        var data = null;
                        try { data = JSON.parse(text); }
                        catch (e) {}
                        return {ok: resp.ok, status: resp.status,
                                data: data};
                    });
                }).then(function (result) {
                    btn.disabled = false;
                    if (result.ok && result.data
                            && result.data.url) {
                        var input = urlInput(root);
                        if (input) {
                            input.value = result.data.url;
                            input.dispatchEvent(new Event(
                                "change", {bubbles: true}));
                        }
                        setStatus(msg(
                            "Desenho guardado. Agora guarda o baralho/carta.",
                            "Drawing saved. Now save the deck/card."));
                    } else {
                        setStatus(
                            ((result.data && result.data.error)
                             || msg("Erro ao guardar.",
                                    "Error saving."))
                            + " (" + result.status + ")");
                    }
                }).catch(function () {
                    btn.disabled = false;
                    setStatus(msg("Erro ao guardar. Tenta outra vez.",
                                  "Error saving. Please try again."));
                });
            });
    }

    function dataUrlToBlob(dataUrl) {
        var parts = dataUrl.split(",");
        var mime = parts[0].match(/:(.*?);/)[1];
        var binary = atob(parts[1]);
        var bytes = new Uint8Array(binary.length);
        for (var i = 0; i < binary.length; i++) {
            bytes[i] = binary.charCodeAt(i);
        }
        return new Blob([bytes], {type: mime});
    }

    function init() {
        document.querySelectorAll(".rg-draw-editor")
            .forEach(initEditor);
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
