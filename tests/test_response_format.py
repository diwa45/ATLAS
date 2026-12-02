"""Deterministic speech and link formatting regressions (no cloud calls)."""
import pytest

from response_format import extract_sources, format_response, speech_text


@pytest.mark.parametrize(('answer', 'expected'), [
    ('Python est utile.\n\nSources :\n- https://docs.python.org/', 'Python est utile.'),
    ('Python is useful.\n## Sources\n- [Python](https://docs.python.org/)', 'Python is useful.'),
    ('Réponse.\n**Références :**\n- Documentation https://example.org', 'Réponse.'),
    ('Answer.\n**Sources**: https://example.com', 'Answer.'),
    ('La salle est B-407 (source : atlas_test.pdf, page 1).', 'La salle est B-407.'),
    ('Read [the guide](https://docs.python.org/3/) for details.', 'Read the guide for details.'),
    ('See https://example.com/page for details.', 'See for details.'),
    ('Read [this article](https://example.org/Topic_(example)) today.', 'Read this article today.'),
    ('Consulte docs.python.org pour les détails.', 'Consulte pour les détails.'),
    ('Python is useful [1].\nSources:\n[1] https://example.com', 'Python is useful.'),
    ('**Bonjour**, voici `ATLAS`.', 'Bonjour, voici ATLAS.'),
    ('Sources:\nhttps://example.com', ''),
    ('Answer.\nSources:\nhttps://example.com\n## Next steps\nInstall Python.', 'Answer.\nNext steps\nInstall Python.'),
    ('La valeur est 3.21 et le fichier atlas_test.pdf.', 'La valeur est 3.21 et le fichier atlas_test.pdf.'),
    ('La réponse est 42. Source : https://example.com', 'La réponse est 42.'),
])
def test_speech_text(answer, expected):
    assert speech_text(answer) == expected


def test_sources_are_deduplicated_and_have_titles():
    answer = '[Python docs](https://docs.python.org/)\nhttps://docs.python.org/\nhttps://fastapi.tiangolo.com/.'
    assert extract_sources(answer) == [
        {'url': 'https://docs.python.org/', 'title': 'Python docs'},
        {'url': 'https://fastapi.tiangolo.com/', 'title': 'fastapi.tiangolo.com'},
    ]


def test_no_unsafe_links():
    assert extract_sources('[click](javascript:alert(1)) https://user:password@example.com') == []


def test_original_response_unchanged():
    answer = 'Bonjour.\nSources:\nhttps://example.org'
    data = format_response(answer)
    assert data['response'] == answer
    assert data['speech_text'] == 'Bonjour.'
    assert data['sources'][0]['url'] == 'https://example.org'
