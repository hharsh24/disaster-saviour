"""Looks at a photo with the two YOLO models: one finds people, one finds damage."""
import os
import threading
from pathlib import Path

# Must be set before YOLO is imported. The app has to work without internet,
# and it must not send usage data or install packages by itself.
os.environ.setdefault('YOLO_OFFLINE', 'true')
os.environ.setdefault('YOLO_AUTOINSTALL', 'false')

MODELS_DIR = Path(__file__).resolve().parent.parent / 'models'
MODEL_FILES = {'people': 'victim_model.pt', 'damage': 'disaster_model.pt'}

# How sure the AI must be before we believe it (0 to 1).
PEOPLE_CONFIDENCE = 0.4
DAMAGE_CONFIDENCE = 0.3


class AiNotReady(Exception):
    """The AI could not check the photo. This is NOT the same as finding nobody."""


_models = {}
_lock = threading.Lock()    # only one photo at a time: YOLO models cannot be shared safely
_status = 'loading'


def ai_status():
    """'loading', 'ready' or 'failed'."""
    return _status


def load_models():
    with _lock:
        _load()


def _load():
    global _status
    if _models:
        return
    try:
        from ultralytics import YOLO
        loaded = {}
        for name, filename in MODEL_FILES.items():
            path = MODELS_DIR / filename
            if not path.exists():
                raise FileNotFoundError(f'{path} is missing')
            loaded[name] = YOLO(path)
        _models.update(loaded)
        _status = 'ready'
        print('AI models are ready.')
    except Exception as error:
        _status = 'failed'
        print(f'AI models could not load: {error}')


def look_at_photo(image):
    """Return every person and every kind of damage found in the photo.

    Raises AiNotReady if the photo could not be checked.
    """
    with _lock:
        _load()     # does nothing if loaded; tries again if it failed before
        if not _models:
            raise AiNotReady('The models are not loaded')
        try:
            return {
                'people': _find(_models['people'], image, PEOPLE_CONFIDENCE),
                'damage': _find(_models['damage'], image, DAMAGE_CONFIDENCE),
            }
        except Exception as error:
            print(f'The AI failed on a photo: {error}')
            raise AiNotReady(str(error)) from error


def _find(model, image, confidence):
    result = model(image, conf=confidence, verbose=False)[0]
    return [
        {
            'name': result.names[int(box.cls[0])].lower(),
            'confidence': round(float(box.conf[0]), 3),
            'box': [round(number, 1) for number in box.xyxy[0].tolist()],   # left, top, right, bottom
        }
        for box in result.boxes
    ]
