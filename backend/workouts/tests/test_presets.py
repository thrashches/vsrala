from django.test import SimpleTestCase

from workouts.presets import build_description, parse_interval_title, suggest_from_title


class IntervalPresetTests(SimpleTestCase):
    def test_parse_5x5(self):
        recipe = parse_interval_title('5x5')
        self.assertIsNotNone(recipe)
        self.assertEqual(recipe.reps, 5)
        self.assertEqual(recipe.work_seconds, 300)
        self.assertEqual(recipe.rest_seconds, 300)
        self.assertEqual(recipe.work_pct, 100)

    def test_parse_cyrillic_and_spaces(self):
        recipe = parse_interval_title('Интервалы 6 х 3')
        self.assertIsNotNone(recipe)
        self.assertEqual(recipe.reps, 6)
        self.assertEqual(recipe.work_seconds, 180)
        self.assertEqual(recipe.work_pct, 110)

    def test_sweet_spot_keyword(self):
        recipe = parse_interval_title('3x12 sweet spot')
        self.assertIsNotNone(recipe)
        self.assertEqual(recipe.work_pct, 88)

    def test_zone2_steady(self):
        recipe = parse_interval_title('Zone 2 90m')
        self.assertIsNotNone(recipe)
        self.assertEqual(recipe.kind, 'steady')
        self.assertEqual(recipe.work_seconds, 90 * 60)
        self.assertEqual(recipe.work_pct, 65)
        self.assertIn('65%', build_description(recipe))
        self.assertIn('195w', build_description(recipe, ftp=300))

    def test_endurance_and_z2_aliases(self):
        for title in ('Z2 60m', 'Endurance 90', 'зона 2 2h'):
            recipe = parse_interval_title(title)
            self.assertIsNotNone(recipe, title)
            self.assertEqual(recipe.kind, 'steady')
            self.assertEqual(recipe.work_pct, 65)

    def test_anaerobic_seconds(self):
        recipe = parse_interval_title('10x30s')
        self.assertIsNotNone(recipe)
        self.assertEqual(recipe.work_seconds, 30)
        self.assertEqual(recipe.rest_seconds, 30)
        self.assertEqual(recipe.work_pct, 150)

    def test_anaerobic_slash(self):
        recipe = parse_interval_title('8x40/20')
        self.assertIsNotNone(recipe)
        self.assertEqual(recipe.work_seconds, 40)
        self.assertEqual(recipe.rest_seconds, 20)
        self.assertGreaterEqual(recipe.work_pct, 120)

    def test_suggest_builds_description(self):
        result = suggest_from_title('5×5')
        self.assertTrue(result['matched'])
        self.assertIn('Main Set 5x', result['description'])
        self.assertIn('- 5m 100%', result['description'])
        self.assertIn('- 5m 50%', result['description'])
        self.assertGreater(result['duration_seconds'], 0)

    def test_suggest_uses_watts_when_ftp_known(self):
        result = suggest_from_title('5×5', ftp=250)
        self.assertTrue(result['matched'])
        self.assertIn('- 5m 250w', result['description'])
        self.assertIn('- 5m 125w', result['description'])
        self.assertIn('125-188w', result['description'])  # warmup ramp 50–75%
        self.assertNotIn('%', result['description'])

    def test_no_match(self):
        self.assertIsNone(parse_interval_title('Групповая покатушка'))
        self.assertIsNone(suggest_from_title('Зомби-райд'))
