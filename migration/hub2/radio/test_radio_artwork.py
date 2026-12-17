"""Offline station, cache and API tests without audio devices."""
from concurrent.futures import Future
from io import BytesIO
import json
from unittest import TestCase, main
from unittest.mock import patch
from PIL import Image

import radio_artwork as art


class Sources(TestCase):
    def test_title_and_artist(self):
        self.assertEqual(art.split_title("A-ha - Take On Me"), ("A-ha", "Take On Me"))
        self.assertEqual(art.split_title("Zprávy"), (None, None))
        self.assertEqual(art.canonical("Píseň (ft. B)"), art.canonical("PISEN (feat. B)"))

    def test_provider_match(self):
        cases = [
            ("zun", {"track": {"artist": "X", "title": "Y", "cover": "01-Cover.webp"}},
             "https://zunradio.cz/onair/01-Cover.webp"),
            ("helax", {"interpret": "X", "song": "Y", "active": True,
                       "image": "https://cdb.radia.cz/content/covers/xy/image(200).jpg"},
             "https://cdb.radia.cz/content/covers/xy/image(200).jpg"),
            ("radio1", {"results": [
                {"artistName": "X", "trackName": "Other", "artworkUrl100": "unused"},
                {"artistName": "X", "trackName": "Y", "artworkUrl100":
                 "https://is1-ssl.mzstatic.com/image/thumb/Music/album.jpg/100x100bb.jpg",
                 "trackViewUrl": "https://music.apple.com/cz/album/y/1"}]},
             "https://is1-ssl.mzstatic.com/image/thumb/Music/album.jpg/200x200bb.jpg"),
        ]
        for station, data, cover in cases:
            with self.subTest(station=station), patch.object(art, 'fetch', return_value=json.dumps(data)), \
                    patch.object(art, 'thumbnail', return_value='picture') as image:
                self.assertEqual(art.lookup(station, 'X', 'Y')[0], 'picture')
                self.assertIsNone(art.lookup(station, 'X', 'Y (Remix)')[0])
                self.assertIsNone(art.lookup(station, 'Other', 'Y')[0])
                image.assert_called_once_with(cover, 256)

    def test_no_placeholder_or_foreign_image(self):
        for url in ('https://cdb.radia.cz/design/img/no-artwork.png', 'https://other.invalid/image.jpg', None):
            data = dict(interpret='A', song='B', image=url, active=True)
            with patch.object(art, 'fetch', return_value=json.dumps(data)), patch.object(art,'thumbnail') as image:
                self.assertEqual(art.lookup('helax','A','B'), (None, None))
                image.assert_not_called()

    def test_thumbnail_bounds(self):
        for side in (256, 1700):
            buf = BytesIO()
            Image.new("RGB", (side, 128)).save(buf, "PNG")
            with patch.object(art, "fetch", return_value=buf.getvalue()):
                if side == 256:
                    raw = art.base64.b64decode(art.thumbnail("unused", 160))
                    self.assertEqual(Image.open(BytesIO(raw)).size, (160, 160))
                else:
                    with self.assertRaises(ValueError):
                        art.thumbnail("unused", 160)


class Cache(TestCase):
    def test_slow_or_failed_image_never_crosses_tracks(self):
        store = art.Artwork()
        self.addCleanup(store.pool.shutdown)
        old, logo, current = Future(), Future(), Future()
        with patch.object(store.pool, 'submit', side_effect=[old, logo, current]) as submit:
            self.assertIsNone(store.get('zun', 'A - B')['cover'])
            self.assertIsNone(store.get('zun', 'A - B')['cover'])
            self.assertEqual(submit.call_count, 2)
            logo.set_result('logo')
            self.assertEqual(store.get('zun', 'C - D')['logo'], 'logo')
            old.set_result(('old', None))
            self.assertIsNone(store.get('zun', 'C - D')['cover'])
            current.set_exception(TimeoutError())
            self.assertIsNone(store.get('zun', 'C - D')['cover'])
            self.assertIsNone(store.get('zun', None)['cover'])
            self.assertEqual(store.get('zun', 'A - B')['cover'], 'old')
            self.assertFalse(store.pending)
            self.assertEqual(submit.call_count, 3)


if __name__ == '__main__':
    main()
