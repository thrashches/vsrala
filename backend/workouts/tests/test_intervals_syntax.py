from decimal import Decimal

from django.test import SimpleTestCase

from workouts.intervals_syntax import parse_and_estimate, serialize_workout_doc


class IntervalsSyntaxTests(SimpleTestCase):
    def test_basic_intervals_workout(self):
        text = (
            'Warmup\n'
            '- 10m ramp 50%-75%\n'
            '\n'
            'Main Set 3x\n'
            '- 4m 95%\n'
            '- 2m 50%\n'
            '\n'
            'Cooldown\n'
            '- 10m 60%\n'
        )
        result = parse_and_estimate(text, ftp=250)
        self.assertEqual(result['duration_seconds'], 2280)
        self.assertEqual(result['planned_load'], Decimal('33.1'))
        names = [s['name'] for s in result['workout_doc']['sections']]
        self.assertEqual(names, ['Warmup', 'Main Set', 'Cooldown'])
        self.assertEqual(result['workout_doc']['sections'][1]['repeats'], 3)

        roundtrip = serialize_workout_doc(result['workout_doc'])
        again = parse_and_estimate(roundtrip, ftp=250)
        self.assertEqual(again['duration_seconds'], 2280)

    def test_hr_percent_is_not_power(self):
        result = parse_and_estimate('- 5m 80% HR', ftp=250)
        target = result['workout_doc']['sections'][0]['steps'][0]['target']
        self.assertEqual(target['type'], 'percent')
        self.assertEqual(target['kind'], 'hr')
        self.assertEqual(target['from'], 80)

    def test_zone_step(self):
        result = parse_and_estimate('- 1h Z2', ftp=250)
        self.assertEqual(result['duration_seconds'], 3600)
        self.assertIsNotNone(result['planned_load'])

    def test_blank_line_ends_standalone_repeat(self):
        """Steps after a blank line must not be multiplied by preceding Nx."""
        text = (
            '- Warmup 10m 150-162w\n'
            '\n'
            '4x\n'
            '- high cadence 1m 180-210w\n'
            '- 1m 180-210w\n'
            '\n'
            '- 1h20m 180-210w\n'
            '- Cooldown 10m 150-162w\n'
        )
        result = parse_and_estimate(text, ftp=300)
        # 10m + 4*(1m+1m) + 80m + 10m = 108m = 6480s
        self.assertEqual(result['duration_seconds'], 6480)
        sections = result['workout_doc']['sections']
        repeats = [s['repeats'] for s in sections]
        self.assertIn(4, repeats)
        self.assertTrue(any(int(s.get('repeats') or 1) == 1 for s in sections[1:]))
