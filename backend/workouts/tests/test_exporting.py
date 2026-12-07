from io import BytesIO
from xml.etree import ElementTree as ET

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from fitparse import FitFile
from rest_framework.test import APIClient

from workouts.exporting import AthleteContext, WorkoutExportError, export_workout

User = get_user_model()

SAMPLE = (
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


def _course_rows(body: bytes) -> list[tuple[str, str]]:
    rows = []
    in_data = False
    for line in body.decode().splitlines():
        if line == '[COURSE DATA]':
            in_data = True
            continue
        if line == '[END COURSE DATA]':
            break
        if in_data:
            minute, value = line.split('\t')
            rows.append((minute, value))
    return rows


class WorkoutExportTests(SimpleTestCase):
    def setUp(self):
        self.athlete = AthleteContext(ftp=250, max_hr=190)

    def test_zwo_matches_intervals_structure(self):
        _, body, content_type = export_workout('zwo', 'VO2', SAMPLE, self.athlete)
        self.assertEqual(content_type, 'application/xml')
        root = ET.fromstring(body)
        self.assertEqual(root.findtext('name'), 'VO2')
        self.assertEqual(root.findtext('sportType'), 'bike')
        workout = root.find('workout')
        tags = [child.tag for child in workout]
        self.assertEqual(tags, ['Warmup', 'IntervalsT', 'Cooldown'])
        warmup = workout.find('Warmup')
        self.assertEqual(warmup.get('Duration'), '600')
        self.assertEqual(warmup.get('PowerLow'), '0.50')
        self.assertEqual(warmup.get('PowerHigh'), '0.75')
        intervals = workout.find('IntervalsT')
        self.assertEqual(intervals.get('Repeat'), '3')
        self.assertEqual(intervals.get('OnDuration'), '240')
        self.assertEqual(intervals.get('OffDuration'), '120')
        self.assertEqual(intervals.get('OnPower'), '0.95')
        self.assertEqual(intervals.get('OffPower'), '0.50')
        cooldown = workout.find('Cooldown')
        self.assertEqual(cooldown.get('PowerLow'), '0.60')
        self.assertEqual(cooldown.get('PowerHigh'), '0.60')

    def test_zwo_includes_cadence_and_prompt(self):
        text = '- Spin 5m 80% 90rpm\n'
        _, body, _ = export_workout('zwo', 'Spin', text, self.athlete)
        root = ET.fromstring(body)
        step = root.find('workout/SteadyState')
        self.assertEqual(step.get('Cadence'), '90')
        self.assertEqual(step.get('Power'), '0.80')
        event = step.find('textevent')
        self.assertEqual(event.get('message'), 'Spin')

    def test_erg_uses_ftp_watts(self):
        _, body, _ = export_workout('erg', 'VO2', SAMPLE, self.athlete)
        text = body.decode()
        self.assertIn('MINUTES WATTS', text)
        self.assertIn('FTP = 250', text)
        rows = _course_rows(body)
        self.assertEqual(rows[0], ('0.00', '125'))
        self.assertEqual(rows[1], ('10.00', '188'))
        self.assertIn(('10.00', '238'), rows)
        self.assertIn(('14.00', '125'), rows)
        self.assertEqual(rows[-2], ('28.00', '150'))
        self.assertEqual(rows[-1], ('38.00', '150'))

    def test_erg_absolute_watts_without_ftp(self):
        _, body, _ = export_workout('erg', 'Watts', '- 5m 200w\n- 5m 100w\n', AthleteContext())
        rows = _course_rows(body)
        self.assertEqual(rows, [
            ('0.00', '200'),
            ('5.00', '200'),
            ('5.00', '100'),
            ('10.00', '100'),
        ])

    def test_erg_requires_ftp_for_percent(self):
        with self.assertRaises(WorkoutExportError):
            export_workout('erg', 'VO2', SAMPLE, AthleteContext())

    def test_mrc_is_percent_of_ftp(self):
        _, body, _ = export_workout('mrc', 'VO2', SAMPLE, self.athlete)
        text = body.decode()
        self.assertIn('MINUTES PERCENT', text)
        rows = _course_rows(body)
        self.assertEqual(rows[0], ('0.00', '50'))
        self.assertEqual(rows[1], ('10.00', '75'))
        self.assertIn(('10.00', '95'), rows)
        self.assertEqual(rows[-1], ('38.00', '60'))

    def test_mrc_requires_ftp_for_absolute_watts(self):
        with self.assertRaises(WorkoutExportError):
            export_workout('mrc', 'Watts', '- 5m 200w\n', AthleteContext())

    def test_fit_resolves_power_and_repeats(self):
        _, body, _ = export_workout('fit', 'VO2', SAMPLE, self.athlete)
        fit = FitFile(BytesIO(body))
        messages = list(fit.get_messages())
        file_id = next(m for m in messages if m.name == 'file_id')
        self.assertEqual(file_id.get_value('type'), 'workout')
        workout = next(m for m in messages if m.name == 'workout')
        self.assertEqual(workout.get_value('sport'), 'cycling')
        self.assertEqual(workout.get_value('wkt_name'), 'VO2')
        # 10 min ramp → 12 slices, 2 interval steps, repeat, cooldown.
        self.assertEqual(workout.get_value('num_valid_steps'), 16)
        steps = [m for m in messages if m.name == 'workout_step']
        self.assertEqual(len(steps), 16)
        powers = []
        repeats = []
        for step in steps:
            if step.get_value('duration_type') == 'repeat_until_steps_cmplt':
                repeats.append((
                    step.get_raw_value('duration_value'),
                    step.get_raw_value('target_value'),
                ))
                continue
            if step.get_value('target_type') == 'power':
                powers.append((
                    step.get_raw_value('custom_target_value_low'),
                    step.get_raw_value('custom_target_value_high'),
                ))
        # 95% of 250 W = 238 W, Garmin absolute offset +1000.
        self.assertIn((1238, 1238), powers)
        # 50% = 125 W.
        self.assertIn((1125, 1125), powers)
        self.assertEqual(repeats, [(12, 3)])

    def test_fit_heart_rate_offset(self):
        _, body, _ = export_workout('fit', 'HR', '- 5m 80% HR\n', self.athlete)
        fit = FitFile(BytesIO(body))
        step = next(m for m in fit.get_messages() if m.name == 'workout_step')
        self.assertEqual(step.get_value('target_type'), 'heart_rate')
        # 80% of 190 = 152 bpm, absolute offset +100.
        self.assertEqual(step.get_raw_value('custom_target_value_low'), 252)
        self.assertEqual(step.get_raw_value('custom_target_value_high'), 252)

    def test_fit_percent_without_ftp_stays_relative(self):
        _, body, _ = export_workout('fit', 'Easy', '- 5m 65%\n', AthleteContext())
        fit = FitFile(BytesIO(body))
        step = next(m for m in fit.get_messages() if m.name == 'workout_step')
        self.assertEqual(step.get_raw_value('custom_target_value_low'), 65)

    def test_empty_workout_is_rejected(self):
        with self.assertRaises(WorkoutExportError):
            export_workout('zwo', 'Empty', '', self.athlete)


@override_settings(ALLOWED_HOSTS=['*'])
class WorkoutDownloadApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='rider@example.com', password='pass12345', is_active=True,
        )
        self.user.ftp = 250
        self.user.max_heart_rate = 190
        self.user.save(update_fields=['ftp', 'max_heart_rate'])
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_download_zwo(self):
        response = self.client.post(
            '/api/workouts/download/',
            {'format': 'zwo', 'name': 'VO2', 'description': SAMPLE},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment', response['Content-Disposition'])
        self.assertIn('VO2.zwo', response['Content-Disposition'])
        self.assertIn(b'<IntervalsT', b''.join(response.streaming_content))

    def test_download_erg_without_ftp(self):
        self.user.ftp = None
        self.user.save(update_fields=['ftp'])
        response = self.client.post(
            '/api/workouts/download/',
            {'format': 'erg', 'name': 'VO2', 'description': SAMPLE},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_download_rejects_bad_syntax(self):
        response = self.client.post(
            '/api/workouts/download/',
            {'format': 'fit', 'name': 'Bad', 'description': '- nope'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
