// ===== SmartAttend - Recognition + blink liveness (self-contained) =====
(function () {
    const panel = document.getElementById("recPanel");
    if (!panel) return;

    const video = document.getElementById("video");
    const canvas = document.getElementById("canvas");
    const placeholder = document.getElementById("placeholder");
    const placeholderText = placeholder.querySelector("span");
    const guide = document.getElementById("guide");
    const promptBox = document.getElementById("prompt");
    const startBtn = document.getElementById("startBtn");
    const stopBtn = document.getElementById("stopBtn");
    const resultBox = document.getElementById("resultBox");

    const BAD_CAMERA = /droidcam|ip webcam|iriun|epoccam|ivcam|camo|virtual|manycam|xsplit|snap camera|nvidia broadcast|phone link|continuity|\bobs\b/i;
    const INTERVAL = 1200;       // recognition check every 1.2 seconds
    const FRAME_COUNT = 26;      // blink pictures
    const FRAME_GAP = 125;       // milliseconds between blink pictures (about 3.2 seconds)
    const MAX_FAILURES = 3;

    let stream = null;
    let running = false;
    let failures = 0;

    function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

    // Result card (textContent only, so a name can never inject HTML)
    function setResult(kind, icon, title, sub) {
        resultBox.className = "result-box " + kind;
        resultBox.textContent = "";
        const i = document.createElement("i");
        i.className = "fa-solid " + icon;
        const box = document.createElement("div");
        const strong = document.createElement("strong");
        strong.textContent = title;
        const span = document.createElement("span");
        span.textContent = sub;
        box.appendChild(strong);
        box.appendChild(span);
        resultBox.appendChild(i);
        resultBox.appendChild(box);
    }
    function showPrompt(t) { promptBox.textContent = t; promptBox.hidden = false; }
    function hidePrompt() { promptBox.hidden = true; }

    function stopStream() {
        if (stream) stream.getTracks().forEach(function (t) { t.stop(); });
        stream = null;
        video.srcObject = null;
    }

    function stopAll(text) {
        running = false;
        stopStream();
        guide.hidden = true;
        hidePrompt();
        placeholder.hidden = false;
        placeholderText.textContent = text || "Camera is off";
        startBtn.disabled = false;
        stopBtn.disabled = true;
    }

    function errorText(e) {
        const n = e && (e.name || e.message);
        if (n === "NotAllowedError") return "Camera blocked. Allow it in Chrome and Windows privacy settings.";
        if (n === "NotFoundError") return "No camera found.";
        if (n === "NotReadableError") return "Camera is used by another app. Close it and try again.";
        if (n === "ONLY_BAD_CAMERA") return "Only a phone or virtual camera was found. Use the laptop webcam.";
        return "Could not open camera: " + n;
    }

    function grabFrame(maxWidth, quality) {
        const w = video.videoWidth, h = video.videoHeight;
        if (!w || !h) return null;
        const scale = Math.min(1, maxWidth / w);
        canvas.width = Math.round(w * scale);
        canvas.height = Math.round(h * scale);
        canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
        return canvas.toDataURL("image/jpeg", quality);
    }

    async function postJSON(url, body) {
        const response = await fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body || {})
        });
        try { return await response.json(); }
        catch (e) { return { success: false, message: "Server error. Check the Flask terminal." }; }
    }

    // ---------- Blink test ----------
    // Returns "verified", "failed", "error" or "stopped"
    async function runLiveness(name) {
        let start;
        try { start = await postJSON("/api/liveness/start"); }
        catch (e) {
            setResult("bad", "fa-plug-circle-xmark", "Server not reachable", "Make sure Flask is running.");
            return "error";
        }
        if (!start.success) {
            setResult("bad", "fa-circle-xmark", "Error", start.message || "Could not start the blink test.");
            return "error";
        }

        setResult("warn", "fa-eye", "Face found: " + name, "Now prove you are real. Follow the message on the camera.");

        const frames = [];
        for (let i = 0; i < FRAME_COUNT; i++) {
            if (!running) { hidePrompt(); return "stopped"; }
            if (i === 0) showPrompt("Look straight at the camera");
            if (i === 6) showPrompt("Please blink your eyes");
            const frame = grabFrame(480, 0.8);
            if (!frame) { hidePrompt(); return "error"; }
            frames.push(frame);
            await sleep(FRAME_GAP);
        }
        hidePrompt();
        setResult("warn", "fa-spinner", "Checking...", "Please wait a moment.");

        let data;
        try { data = await postJSON("/api/liveness/verify", { frames: frames }); }
        catch (e) {
            setResult("bad", "fa-plug-circle-xmark", "Server not reachable", "Make sure Flask is running.");
            return "error";
        }
        if (!running) return "stopped";

        if (!data.success) {
            setResult("bad", "fa-circle-xmark", "Error", data.message || "Something went wrong.");
            return "error";
        }

        switch (data.result) {
                       case "verified": {
                const info = data.name + " · " + data.roll_number + " · " + data.branch +
                    " · Semester " + data.semester;
                if (data.attendance === "already") {
                    setResult("warn", "fa-circle-info", "Attendance already marked today",
                        info + " (first marked at " + data.time + ")");
                } else {
                    setResult("ok", "fa-circle-check", "Liveness verified. Attendance marked",
                        info + " at " + data.time);
                }
                return "verified";
            }
            case "no_blink":
                setResult("bad", "fa-eye-slash", "No blink detected",
                    "Please blink once, clearly, when the message says so.");
                break;
            case "no_face":
                setResult("warn", "fa-face-meh", "Face was lost",
                    "Keep your face inside the oval for the whole test.");
                break;
            case "eyes_hidden":
                setResult("warn", "fa-glasses", "Eyes not visible",
                    "Remove glare on glasses and keep your eyes open and visible.");
                break;
            case "many_faces":
                setResult("warn", "fa-users", "More than one face", "Only one person should be in front of the camera.");
                break;
            case "inconsistent":
                setResult("bad", "fa-user-slash", "Face changed during the test", "Please try again.");
                break;
            case "unknown":
                setResult("bad", "fa-user-slash", "Not recognised", "This face does not match any registered student.");
                break;
            case "expired":
                setResult("warn", "fa-clock", "Test expired", "Please try again.");
                break;
            default:
                setResult("warn", "fa-circle-question", "Try again", "The test could not be completed.");
        }
        return "failed";
    }

    // ---------- Recognition loop, then blink test ----------
    async function loop() {
        while (running) {
            const frame = grabFrame(640, 0.85);
            if (frame) {
                let data = null;
                try {
                    data = await postJSON("/api/recognize", { frame: frame });
                } catch (e) {
                    if (!running) break;
                    setResult("bad", "fa-plug-circle-xmark", "Server not reachable", "Make sure Flask is running.");
                }
                if (!running) break;

                if (data) {
                    if (!data.success) {
                        setResult("bad", "fa-circle-xmark", "Error", data.message || "Something went wrong.");
                    } else if (data.result === "match") {
                        const outcome = await runLiveness(data.name);
                        if (outcome === "verified") {
                            stopAll("Done. Click Start Camera to scan the next student.");
                            failures = 0;
                            return;
                        }
                        if (outcome === "failed") {
                            failures++;
                            if (failures >= MAX_FAILURES) {
                                stopAll("Too many failed attempts.");
                                setResult("bad", "fa-ban", "Blink check failed " + MAX_FAILURES + " times",
                                    "Click Start Camera to try again, or ask the teacher for help.");
                                return;
                            }
                            await sleep(2500);      // let the student read the message
                        }
                    } else if (data.result === "unknown") {
                        setResult("bad", "fa-user-slash", "Not recognised", "This face does not match any registered student.");
                    } else if (data.result === "no_face") {
                        setResult("warn", "fa-face-meh", "No face found", "Look at the camera and keep your face inside the oval.");
                    } else if (data.result === "many_faces") {
                        setResult("warn", "fa-users", "More than one face", "Only one person should be in front of the camera.");
                    } else if (data.result === "no_registered") {
                        setResult("warn", "fa-database", "No registered faces", "Register at least one student's face first.");
                    }
                }
            }
            await sleep(INTERVAL);
        }
    }

    // Laptop-only check
    const ua = navigator.userAgent || "";
    if (/Mobi|Android|iPhone|iPad|iPod|Tablet|Silk|Kindle|PlayBook/i.test(ua) ||
        (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) {
        placeholderText.textContent = "Face scanning works only on a laptop or desktop.";
        startBtn.disabled = true;
        return;
    }

    startBtn.addEventListener("click", async function () {
        startBtn.disabled = true;
        failures = 0;
        placeholderText.textContent = "Opening camera... click Allow if Chrome asks.";

        try {
            if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
                throw new Error("Use Chrome and open http://127.0.0.1:5000");
            }
            stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });

            if (BAD_CAMERA.test(stream.getVideoTracks()[0].label)) {
                const good = (await navigator.mediaDevices.enumerateDevices())
                    .filter(function (d) { return d.kind === "videoinput" && !BAD_CAMERA.test(d.label); });
                stopStream();
                if (good.length === 0) throw new Error("ONLY_BAD_CAMERA");
                stream = await navigator.mediaDevices.getUserMedia({
                    video: { deviceId: { exact: good[0].deviceId } }, audio: false
                });
            }

            video.srcObject = stream;
            await video.play();
            placeholder.hidden = true;
            guide.hidden = false;
            stopBtn.disabled = false;
            setResult("warn", "fa-spinner", "Looking for a face...", "Face the camera.");
            running = true;
            loop();
        } catch (e) {
            stopStream();
            startBtn.disabled = false;
            placeholderText.textContent = errorText(e);
        }
    });

    stopBtn.addEventListener("click", function () {
        stopAll("Camera is off");
        setResult("", "fa-user", "Stopped", "Click Start Camera to begin again.");
    });

    window.addEventListener("pagehide", function () { running = false; stopStream(); });
})();
