from dataclasses import dataclass
from functools import lru_cache
import os
from threading import RLock

from django.conf import settings

from .models import Missing, MissingChild


COSINE_SIMILARITY_THRESHOLD = 0.363
MINIMUM_SIMILARITY_MARGIN = 0.08
DETECTOR_MODEL = "face_detection_yunet_2023mar.onnx"
RECOGNIZER_MODEL = "face_recognition_sface_2021dec.onnx"
_MATCHING_LOCK = RLock()


class FaceMatchingUnavailable(Exception):
    pass


class FaceMatchingError(Exception):
    pass


@dataclass
class FaceMatchDecision:
    result: str
    child: MissingChild | None = None
    similarity: float | None = None


@lru_cache(maxsize=1)
def _load_recognizer():
    try:
        import cv2
    except (ImportError, OSError) as exc:
        raise FaceMatchingUnavailable from exc

    model_directory = os.path.join(settings.BASE_DIR, "model")
    detector_path = os.path.join(model_directory, DETECTOR_MODEL)
    recognizer_path = os.path.join(model_directory, RECOGNIZER_MODEL)
    if not os.path.isfile(detector_path) or not os.path.isfile(recognizer_path):
        raise FaceMatchingUnavailable("OpenCV face model files are missing.")

    try:
        detector = cv2.FaceDetectorYN_create(
            detector_path, "", (320, 320), 0.9, 0.3, 5000
        )
        recognizer = cv2.FaceRecognizerSF_create(recognizer_path, "")
    except (cv2.error, AttributeError, OSError) as exc:
        raise FaceMatchingUnavailable("OpenCV could not load the face models.") from exc
    return cv2, detector, recognizer


def choose_candidate(
    similarities,
    threshold=COSINE_SIMILARITY_THRESHOLD,
    margin=MINIMUM_SIMILARITY_MARGIN,
):
    ranked = sorted(similarities, key=lambda item: item[0], reverse=True)
    if not ranked:
        return None

    best_similarity, best_child = ranked[0]
    if best_similarity < threshold:
        return None
    if len(ranked) > 1 and best_similarity - ranked[1][0] < margin:
        return None
    return best_child


def _face_feature(image_file, cv2, detector, recognizer):
    try:
        import numpy as np
    except (ImportError, OSError) as exc:
        raise FaceMatchingUnavailable from exc

    image_file.seek(0)
    image_bytes = np.frombuffer(image_file.read(), dtype=np.uint8)
    image = cv2.imdecode(image_bytes, cv2.IMREAD_COLOR)
    if image is None:
        raise FaceMatchingError("OpenCV could not decode the image.")

    height, width = image.shape[:2]
    detector.setInputSize((width, height))
    _, faces = detector.detect(image)
    if faces is None or len(faces) == 0:
        return None

    largest_face = max(faces, key=lambda face: float(face[2] * face[3]))
    aligned_face = recognizer.alignCrop(image, largest_face)
    return recognizer.feature(aligned_face)


def find_possible_match(uploaded_photo, candidates):
    with _MATCHING_LOCK:
        return _find_possible_match(uploaded_photo, candidates)


def _find_possible_match(uploaded_photo, candidates):
    try:
        cv2, detector, recognizer = _load_recognizer()
        query_feature = _face_feature(uploaded_photo, cv2, detector, recognizer)
        if query_feature is None:
            return FaceMatchDecision(Missing.MATCH_NO_FACE)

        similarities = []
        for child in candidates:
            try:
                with child.photo.open("rb") as image_file:
                    child_feature = _face_feature(image_file, cv2, detector, recognizer)
            except (OSError, ValueError, RuntimeError, cv2.error):
                continue
            if child_feature is None:
                continue
            score = float(
                recognizer.match(
                    query_feature,
                    child_feature,
                    cv2.FaceRecognizerSF_FR_COSINE,
                )
            )
            similarities.append((score, child))

        if not similarities:
            return FaceMatchDecision(Missing.MATCH_NONE)

        child = choose_candidate(similarities)
        if child is None:
            return FaceMatchDecision(
                Missing.MATCH_NONE,
                similarity=max(score for score, _candidate in similarities),
            )

        similarity = next(score for score, candidate in similarities if candidate.pk == child.pk)
        return FaceMatchDecision(Missing.MATCH_POSSIBLE, child=child, similarity=similarity)
    except (FaceMatchingUnavailable, FaceMatchingError):
        raise
    except Exception as exc:
        raise FaceMatchingError("OpenCV face comparison failed.") from exc