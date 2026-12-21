# ===== SmartAttend - Face service =====
# Turns webcam pictures into face encodings (128 numbers).
# Pictures are handled in memory only and are NEVER saved to disk.
import base64
import binascii

import cv2
import numpy as np
import face_recognition

# Smaller number = stricter matching
MATCH_TOLERANCE = 0.5          # used in Phase 7C to recognise a student
DUPLICATE_TOLERANCE = 0.45     # used to refuse the same face under two students
SAME_PERSON_TOLERANCE = 0.6    # all 5 frames must show the same person

MAX_WIDTH = 800
MAX_IMAGE_BYTES = 2 * 1024 * 1024


def decode_image(data_url):
    """Turn 'data:image/jpeg;base64,...' into an RGB numpy image. Raises ValueError if invalid."""
    if not isinstance(data_url, str) or not data_url.startswith("data:image/jpeg;base64,"):
        raise ValueError("Not a JPEG image")

    try:
        raw = base64.b64decode(data_url.split(",", 1)[1], validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Bad image data")

    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Image too large")

    bgr = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError("Image could not be read")

    height, width = bgr.shape[:2]
    if width > MAX_WIDTH:
        scale = MAX_WIDTH / width
        bgr = cv2.resize(bgr, (MAX_WIDTH, int(height * scale)), interpolation=cv2.INTER_AREA)

    return np.ascontiguousarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


def encode_single_face(image):
    """Return ('ok', encoding), ('none', None) or ('many', None)."""
    locations = face_recognition.face_locations(image)
    if len(locations) == 0:
        return "none", None
    if len(locations) > 1:
        return "many", None
    encoding = face_recognition.face_encodings(image, known_face_locations=locations)[0]
    return "ok", encoding


def all_similar(encodings):
    """True if every encoding looks like the first one (same person in all frames)."""
    if len(encodings) < 2:
        return True
    distances = face_recognition.face_distance(encodings[1:], encodings[0])
    return float(distances.max()) <= SAME_PERSON_TOLERANCE


def matches_any(known, candidates, tolerance):
    """True if any candidate encoding is close to any of the known encodings."""
    for candidate in candidates:
        if float(face_recognition.face_distance(known, candidate).min()) <= tolerance:
            return True
    return False


def encodings_to_bytes(encodings):
    """Pack a list of encodings into bytes for the database (numbers only)."""
    return np.array(encodings, dtype=np.float64).tobytes()


def bytes_to_encodings(blob):
    """Unpack bytes from the database into an (n, 128) array."""
    return np.frombuffer(blob, dtype=np.float64).reshape(-1, 128)
def find_best_match(encoding, people):
    """people = list of dicts, each with a 'known' array of shape (n, 128).
    Returns the best matching person, or None if nobody is close enough
    (or if two people match almost equally, which is unsafe)."""
    scored = []
    for person in people:
        distance = float(face_recognition.face_distance(person["known"], encoding).min())
        scored.append((distance, person))

    if not scored:
        return None

    scored.sort(key=lambda item: item[0])
    best_distance, best_person = scored[0]

    if best_distance > MATCH_TOLERANCE:
        return None
    # Two different students both very close: refuse instead of guessing
    if len(scored) > 1 and (scored[1][0] - best_distance) < 0.04:
        return None
    return best_person
# ===================== Phase 8: blink detection (liveness) =====================
BLINK_CLOSED_RATIO = 0.75      # eye counts as closed below 75% of its open size
BLINK_MIN_DROP = 0.04          # and it must drop by at least this much
BLINK_REOPEN_RATIO = 0.88      # eye counts as open again above 88% of its open size
MIN_BASELINE_EAR = 0.18        # below this the eyes are not visible enough
MAX_CLOSED_FRAMES = 5          # a blink is short; longer means eyes simply shut
MIN_FACE_FRAME_SHARE = 0.8     # at least 80% of frames must contain one face
DEBUG_EAR = True               # prints eye values in the Flask terminal


def eye_aspect_ratio(eye):
    """Eye Aspect Ratio from the 6 points of one eye. Big = open, small = closed."""
    p = np.array(eye, dtype=float)
    vertical = np.linalg.norm(p[1] - p[5]) + np.linalg.norm(p[2] - p[4])
    horizontal = np.linalg.norm(p[0] - p[3])
    return vertical / (2.0 * horizontal) if horizontal > 0 else 0.0


def detect_blink(ears):
    """ears = list of EAR numbers (None where no single face was found).
    Returns (status, baseline). Status: blink, no_blink, no_face, eyes_hidden."""
    valid = [e for e in ears if e is not None]
    if len(valid) < max(8, int(len(ears) * MIN_FACE_FRAME_SHARE)):
        return "no_face", 0.0

    baseline = float(np.percentile(valid, 75))      # typical "eyes open" value
    if baseline < MIN_BASELINE_EAR:
        return "eyes_hidden", baseline

    closed_limit = min(baseline * BLINK_CLOSED_RATIO, baseline - BLINK_MIN_DROP)
    open_limit = baseline * BLINK_REOPEN_RATIO

    seen_open = False
    closed_run = 0
    for e in ears:
        if e is None:
            closed_run = 0
            continue
        if e >= open_limit:
            if seen_open and 1 <= closed_run <= MAX_CLOSED_FRAMES:
                return "blink", baseline            # open -> closed -> open found
            closed_run = 0
            seen_open = True
        elif e <= closed_limit and seen_open:
            closed_run += 1
            if closed_run > MAX_CLOSED_FRAMES:      # eyes stayed shut too long
                closed_run = 0
                seen_open = False
    return "no_blink", baseline


def analyse_burst(images):
    """Check a short burst of pictures. Returns a dict with 'status' and, if ok,
    'encodings' (face encodings of 3 open-eye frames)."""
    ears, locations_list = [], []

    for image in images:
        # upsample 0 = faster; the face is large because the student sits close
        locs = face_recognition.face_locations(image, number_of_times_to_upsample=0)
        if len(locs) > 1:
            return {"status": "many_faces"}
        if len(locs) == 0:
            ears.append(None)
            locations_list.append(None)
            continue

        landmarks = face_recognition.face_landmarks(image, face_locations=locs)
        if not landmarks:
            ears.append(None)
            locations_list.append(None)
            continue

        lm = landmarks[0]
        ear = (eye_aspect_ratio(lm["left_eye"]) + eye_aspect_ratio(lm["right_eye"])) / 2.0
        ears.append(ear)
        locations_list.append(locs[0])

    if DEBUG_EAR:
        print("EAR values:", [None if e is None else round(e, 2) for e in ears])

    status, baseline = detect_blink(ears)
    if DEBUG_EAR:
        print("Blink result:", status, "| open level:", round(baseline, 2))
    if status != "blink":
        return {"status": status}

    # Identity: use frames where the eyes are open (first, middle, last)
    open_idx = [i for i, e in enumerate(ears)
                if e is not None and e >= baseline * BLINK_REOPEN_RATIO]
    if len(open_idx) < 2:
        return {"status": "no_face"}
    pick = sorted(set([open_idx[0], open_idx[len(open_idx) // 2], open_idx[-1]]))

    encodings = []
    for i in pick:
        found = face_recognition.face_encodings(images[i], known_face_locations=[locations_list[i]])
        if found:
            encodings.append(found[0])
    if len(encodings) < 2:
        return {"status": "no_face"}

    # The same person must be in all the frames
    if not all_similar(encodings):
        return {"status": "inconsistent"}

    return {"status": "ok", "encodings": encodings}
