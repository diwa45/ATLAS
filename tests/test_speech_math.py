"""Speech arithmetic regression tests; no requests to Gemini."""
from io import BytesIO

import pytest

from response_format import format_response, speech_text


@pytest.mark.parametrize(('answer', 'language', 'expected'), [
    ('Le résultat de 147 * 28 est **4116**.', 'fr-CA', 'Le résultat de 147 fois 28 est 4116.'),
    ('147*28 = 4116', 'en-US', '147 times 28 equals 4116'),
    ('100 / 5', 'fr-CA', '100 divisé par 5'),
    ('100 ÷ 5', 'en-US', '100 divided by 5'),
    ('10 + 5', 'fr-CA', '10 plus 5'),
    ('20 - 8', 'en-US', '20 minus 8'),
    ('2^3', 'fr-CA', '2 puissance 3'),
    ('2^3', 'en-US', '2 to the power of 3'),
    ('50%', 'fr-CA', '50 pour cent'),
    ('50 %', 'en-US', '50 percent'),
    ('x = 10', 'fr-CA', 'x égale 10'),
    ('x = 10', 'en-US', 'x equals 10'),
    ('5 > 3', 'fr-CA', '5 est supérieur à 3'),
    ('3 <= 5', 'en-US', '3 is less than or equal to 5'),
    ('2 * 3 * 4', 'fr-CA', '2 fois 3 fois 4'),
    ('**2,5 × 4 = 10**', 'fr-CA', '2,5 fois 4 égale 10'),
    ('Calcule `147 * 28`.', 'fr-CA', 'Calcule 147 fois 28.'),
    ('2026-12-02, 02/12/2026, version 3.21, B-407.', 'fr-CA', '2026-12-02, 02/12/2026, version 3.21, B-407.'),
    ('Use `return 147 * 28`.', 'en-US', 'Use return 147 * 28.'),
    ('```python\nresult = 147 * 28\npower = 2**3\n```\n147 * 28 = 4116', 'en-US', 'result = 147 * 28\npower = 2**3\n147 times 28 equals 4116'),
    ('~~~js\nconst x = 2 * 3;\n~~~\n2 * 3', 'fr-CA', 'const x = 2 * 3;\n2 fois 3'),
    ('10 % 3', 'en-US', '10 % 3'),
    ('2**3', 'fr-CA', '2**3'),
    ('**Résultat de `2 * 3` : 6**', 'fr-CA', 'Résultat de 2 fois 3: 6'),
])
def test_math_speech(answer, language, expected):
    assert speech_text(answer, language) == expected


def test_visual_answer_and_sources_unchanged():
    answer = '147 * 28 = **4116**\nSources:\nhttps://example.org'
    data = format_response(answer, 'en-US')
    assert data['response'] == answer
    assert data['speech_text'] == '147 times 28 equals 4116'
    assert data['sources'] == [{'url': 'https://example.org', 'title': 'example.org'}]


@pytest.mark.parametrize(('language', 'expected'), [
    ('fr-CA', '147 fois 28'), ('en-US', '147 times 28'),
])
def test_chat_language(monkeypatch, language, expected):
    import api
    from fastapi.testclient import TestClient

    monkeypatch.setattr(api, 'run_agent', lambda _, **kwargs: '147 * 28')
    with TestClient(api.app, base_url='http://127.0.0.1:8000') as client:
        response = client.post('/chat', json={'message': 'test', 'language': language})
    assert response.status_code == 200
    assert response.json()['response'] == '147 * 28'
    assert response.json()['speech_text'] == expected


def test_vision_language(monkeypatch):
    import api
    from fastapi.testclient import TestClient
    from PIL import Image

    monkeypatch.setattr(api, 'analyze_image', lambda *_: '147 * 28')
    image = BytesIO()
    Image.new('RGB', (8, 8)).save(image, format='PNG')
    with TestClient(api.app, base_url='http://127.0.0.1:8000') as client:
        response = client.post('/vision', data={'message': 'test', 'language': 'en-US'},
                               files={'image': ('test.png', image.getvalue(), 'image/png')})
    assert response.status_code == 200
    assert response.json()['speech_text'] == '147 times 28'
    assert response.json()['response'] == '147 * 28'
