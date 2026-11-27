"""Synthetic, isolated directory in the official data format; never shipped as coverage."""
from . import addresses


def install_test_directory(extra=False):
    streets = [('Есенина улица', [('1 к 2', 3)]), ('Муринская дорога', [('8 к 4', 3)]),
               ('Лодейнопольская улица', [('7', 1)]), ('Сосновая улица', [('1', 3)])]
    if extra:
        streets.append(('Есенена улица', [('1 к 2', 1)]))
    width = 100
    addresses.install({'streets_max_length': width,
        'streets': ''.join(name.ljust(width) for name, _ in streets),
        'homes': [[{'id': i * 10 + j, 't': title, 's': status, 'ir': True, 'ipa': False}
                   for j, (title, status) in enumerate(homes)] for i, (_, homes) in enumerate(streets)]})
