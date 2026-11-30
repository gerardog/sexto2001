import hashlib
import importlib.util
import json
from pathlib import Path
import unittest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('recover', ROOT / 'scripts/recover_photos.py')
assert spec is not None and spec.loader is not None
recover = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recover)

class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((ROOT / 'recuperadas/manifest.json').read_text())

    def test_all_96_inputs_preserved_and_decodable(self):
        items = self.report['received_images']
        self.assertEqual(len(items), 96)
        self.assertEqual(len({i['id'] for i in items}), 96)
        for item in items:
            path = ROOT / 'recuperadas' / item['file']
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), item['sha256'])
            with Image.open(path) as image:
                self.assertEqual(image.size, (item['width'], item['height']))
                image.verify()
            with Image.open(ROOT / 'recuperadas' / item['thumbnail']) as image:
                image.verify()

    def test_every_historical_reference_has_a_review_result(self):
        scanned = {r['path'] for r in recover.inventory()}
        recorded = {r['path'] for r in self.report['historical_images']}
        self.assertEqual(scanned, recorded)
        self.assertIn('textos/buscado2.jpg', recorded)
        self.assertIn('textos/pavo.gif', recorded)
        self.assertIn('textos/winmp.gif', recorded)
        self.assertNotIn('fotos/_t.jpg', recorded)

    def test_assigned_files_are_real_images_and_exact_received_copies(self):
        items = {i['id']: i for i in self.report['received_images']}
        for record in self.report['historical_images']:
            target = ROOT / record['path']
            self.assertEqual(target.exists(), record['exists_after'])
            if record['status'] != 'restaurada':
                continue
            self.assertIn(record['confidence'], ('alta', 'media'))
            self.assertTrue(record['reason'])
            self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), items[record['source_id']]['sha256'])
            with Image.open(target) as image:
                image.verify()
            if 'thumbnail' in record:
                with Image.open(ROOT / record['thumbnail']) as thumb:
                    self.assertLessEqual(thumb.width, 240)
                    self.assertLessEqual(thumb.height, 160)

    def test_no_vacation_photos_passed_off_as_graduation(self):
        for record in self.report['historical_images']:
            if record['path'].startswith('textos/fotosfiesta/'):
                self.assertEqual(record['status'], 'sin_correspondencia_segura')

    def test_counts_are_consistent(self):
        refs = self.report['historical_images']
        summary = self.report['summary']
        self.assertEqual(summary['historical_references'], len(refs))
        self.assertEqual(summary['restored'] + summary['already_present'] + summary['unresolved'], len(refs))
        self.assertEqual(summary['high_confidence'] + summary['medium_confidence'], summary['restored'])
        self.assertEqual(summary['generated_historical_thumbnails'], sum('thumbnail' in r for r in refs))

if __name__ == '__main__':
    unittest.main()
