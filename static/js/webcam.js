const PHONE_CAMERA_WORDS =
    /droidcam|ip webcam|iriun|epoccam|ivcam|camo|virtual|manycam|xsplit|snap camera|nvidia broadcast|phone link|continuity|\bobs\b/i;

function isMobileOrTablet() {
    const ua = navigator.userAgent || "";
    if (/Mobi|Android|iPhone|iPad|iPod|Tablet|Silk|Kindle|PlayBook/i.test(ua)) return true;
    if (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1) return true;
    return false;
}

async function openLaptopCamera(videoElement) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        throw new Error("UNSUPPORTED");
    }
    const size = { width: { ideal: 640 }, height: { ideal: 480 } };
    let stream = await navigator.mediaDevices.getUserMedia({ video: size, audio: false });

    const devices = (await navigator.mediaDevices.enumerateDevices())
        .filter(function (d) { return d.kind === "videoinput"; });
    const allowed = devices.filter(function (d) { return !PHONE_CAMERA_WORDS.test(d.label); });

    if (allowed.length === 0) {
        stopCamera(stream);
        throw new Error("NO_LAPTOP_CAMERA");
    }

    const currentLabel = stream.getVideoTracks()[0].label;
    if (PHONE_CAMERA_WORDS.test(currentLabel)) {
        stopCamera(stream);
        stream = await navigator.mediaDevices.getUserMedia({
            video: Object.assign({ deviceId: { exact: allowed[0].deviceId } }, size),
            audio: false
        });
    }

    videoElement.srcObject = stream;
    await videoElement.play();
    return stream;
}

function stopCamera(stream) {
    if (stream) {
        stream.getTracks().forEach(function (track) { track.stop(); });
    }
}

function grabFrame(videoElement, canvasElement) {
    const w = videoElement.videoWidth;
    const h = videoElement.videoHeight;
    if (!w || !h) return null;
    const scale = Math.min(1, 640 / w);
    canvasElement.width = Math.round(w * scale);
    canvasElement.height = Math.round(h * scale);
    canvasElement.getContext("2d").drawImage(videoElement, 0, 0, canvasElement.width, canvasElement.height);
    return canvasElement.toDataURL("image/jpeg", 0.85);
}

function cameraErrorText(error) {
    const name = error && (error.name || error.message);
    if (name === "NotAllowedError" || name === "PermissionDeniedError") {
        return "Camera permission was blocked. Allow the camera in Chrome and in Windows privacy settings.";
    }
    if (name === "NotFoundError" || name === "OverconstrainedError") return "No camera was found on this computer.";
    if (name === "NotReadableError") return "The camera is being used by another app. Close it and try again.";
    if (name === "NO_LAPTOP_CAMERA") return "Only a phone or virtual camera was found. Face scanning needs the laptop's own webcam.";
    if (name === "UNSUPPORTED") return "This browser cannot open the camera. Use Google Chrome and open http://127.0.0.1:5000";
    return "Could not open the camera (" + name + ").";
}
