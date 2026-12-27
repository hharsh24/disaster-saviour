"""The AI code itself: failing safely, and seeing the right things in real photos."""
import zipfile

import pytest
from PIL import Image

from ml import inference
from ml.evaluate import DATASET
from ml.photo import open_photo

GRAY = Image.new('RGB', (64, 64), 'gray')


@pytest.fixture
def no_models(monkeypatch):
    """Start as if nothing has been loaded yet."""
    monkeypatch.setattr(inference, '_models', {})
    monkeypatch.setattr(inference, '_status', 'loading')


def test_missing_model_file_is_an_error_not_an_empty_answer(no_models, monkeypatch, tmp_path):
    pytest.importorskip('ultralytics')
    monkeypatch.setattr(inference, 'MODELS_DIR', tmp_path)
    with pytest.raises(inference.AiNotReady):
        inference.look_at_photo(GRAY)
    assert inference.ai_status() == 'failed'


def test_model_that_crashes_is_an_error_not_an_empty_answer(no_models, monkeypatch):
    def crash(*args, **options):
        raise RuntimeError('not enough memory')
    monkeypatch.setattr(inference, '_models', {'people': crash, 'damage': crash})
    with pytest.raises(inference.AiNotReady):
        inference.look_at_photo(GRAY)


def test_real_models_on_real_photos():
    """Slow: loads the real AI. If this fails after you change a model, run ml.evaluate."""
    pytest.importorskip('ultralytics')

    def names(path):
        with zipfile.ZipFile(DATASET) as archive:
            image, _ = open_photo(archive.read(path))
        return {thing['name'] for thing in inference.look_at_photo(image)['damage']}

    assert 'flood' in names('dataset/Flood/flood_01.jpg')
    assert 'fire' in names('dataset/Fire/fire_00.jpg')
    assert names('dataset/Normal/normal_01.jpg') == set()
    assert inference.ai_status() == 'ready'
