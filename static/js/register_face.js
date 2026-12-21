// ===== SmartAttend - Face registration page (self-contained) =====
(function () {
    console.log("register_face.js loaded");

    const panel = document.getElementById("scanPanel");
    if (!panel) { console.log("scanPanel not found (blocked page?)"); return; }

    const studentId = panel.dataset.studentId;
    const video = document.getElementById("video");
    const canvas = document.getElementById("canvas");
    const placeholder = document.getElementById("placeholder");
    const placeholderText = placeholder.querySelector("span");
    const guide = document.getElementById("guide");
    const promptBox = document.getElementById("prompt");
    const startBtn = document.getElementById("startBtn");
    const scanBtn = document.getElementById("scanBtn");
    const doneLink = document.getElementById("doneLink");
    const messageBox = document.getElementById("scanMessage");

    const BAD_CAMERA = /droidcam|ip webcam|iriun|epoccam|ivcam|camo|virtual|manycam|xsplit|snap camera|nvidia broadcast|phone link|continuity|\bobs\b/i;
    const STEPS = [
         "Look straight at the camera",
        "Keep looking straight",
        "Look straight and relax your face",
        "Keep looking straight",
        "Look straight and blink naturally"
    ];

    let stream = null;
    let scanning = false;

    function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

    // Status shown INSIDE the camera box so you cannot miss it
    function status(text) {
        console.log("STATUS:", text);
        placeholder.hidden = false;
        placeholderText.textContent = text;
    }
    function showMessage(text, type) {
        messageBox.textContent = text;
        messageBox.className = "alert " + type;
        messageBox.hidden = false;
    }
    function hideMessage() { messageBox.hidden = true; }
    function showPrompt(t) { promptBox.textContent = t; promptBox.hidden = false; }
    function hidePrompt() { promptBox.hidden = true; }

    function stopStream() {
        if (stream) { stream.getTracks().forEach(function (t) { t.stop(); }); }
        stream = null;
        video.srcObject = null;
    }

    function cameraOff(text) {
        stopStream();
        guide.hidden = true;
        scanBtn.disabled = true;
        startBtn.disabled = false;
        status(text || "Camera is off");
    }

    function errorText(e) {
        const n = e && (e.name || e.message);
        if (n === "NotAllowedError") return "Camera blocked. Allow it in Chrome (lock icon > Camera) and Windows privacy settings.";
        if (n === "NotFoundError") return "No camera found.";
        if (n === "NotReadableError") return "Camera is used by another app. Close Zoom/Teams/Camera app.";
        if (n === "ONLY_BAD_CAMERA") return "Only a phone or virtual camera was found. Use the laptop webcam.";
        return "Could not open camera: " + n;
    }

    // Laptop-only check
    const ua = navigator.userAgent || "";
    if (/Mobi|Android|iPhone|iPad|iPod|Tablet|Silk|Kindle|PlayBook/i.test(ua) ||
        (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) {
        status("Face scanning works only on a laptop or desktop.");
        startBtn.disabled = true;
        return;
    }

    startBtn.addEventListener("click", async function () {
        console.log("Start Camera clicked");
        hideMessage();
        startBtn.disabled = true;
        status("Opening camera... click Allow if Chrome asks.");

        try {
            if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
                throw new Error("Use Chrome and open http://127.0.0.1:5000");
            }
            stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });

            const label = stream.getVideoTracks()[0].label;
            console.log("Camera opened:", label);

            if (BAD_CAMERA.test(label)) {
                const devices = (await navigator.mediaDevices.enumerateDevices())
                    .filter(function (d) { return d.kind === "videoinput" && !BAD_CAMERA.test(d.label); });
                stopStream();
                if (devices.length === 0) throw new Error("ONLY_BAD_CAMERA");
                stream = await navigator.mediaDevices.getUserMedia({
                    video: { deviceId: { exact: devices[0].deviceId } }, audio: false
                });
            }

            video.srcObject = stream;
            await video.play();
            placeholder.hidden = true;
            guide.hidden = false;
            scanBtn.disabled = false;
            console.log("Video playing");
        } catch (e) {
            console.error("Camera error:", e);
            stopStream();
            startBtn.disabled = false;
            status(errorText(e));
        }
    });

    scanBtn.addEventListener("click", async function () {
        if (!stream || scanning) return;
        scanning = true;
        scanBtn.disabled = true;
        hideMessage();

        const frames = [];
        showPrompt("Get ready...");
        await sleep(1500);

        for (const step of STEPS) {
            showPrompt(step);
            await sleep(1300);
            const w = video.videoWidth, h = video.videoHeight;
            if (!w || !h) {
                hidePrompt();
                showMessage("Camera not ready. Try again.", "error");
                scanning = false; scanBtn.disabled = false;
                return;
            }
            const scale = Math.min(1, 640 / w);
            canvas.width = Math.round(w * scale);
            canvas.height = Math.round(h * scale);
            canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
            frames.push(canvas.toDataURL("image/jpeg", 0.85));
        }

        hidePrompt();
        showMessage("Checking the face. Please wait...", "info");

        let data;
        try {
            const response = await fetch("/api/students/" + studentId + "/face", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ frames: frames })
            });
            try { data = await response.json(); }
            catch (e) { data = { success: false, message: "Server error. Check the Flask terminal." }; }
        } catch (e) {
            data = { success: false, message: "Cannot reach the server. Is Flask running?" };
        }

        if (data.success) {
            showMessage(data.message, "success");
            cameraOff("Face registered. Camera is off.");
            doneLink.hidden = false;
        } else {
            showMessage(data.message, "error");
            scanBtn.disabled = false;
        }
        messageBox.scrollIntoView({ behavior: "smooth", block: "center" });
        scanning = false;
    });

    window.addEventListener("pagehide", stopStream);
})();
