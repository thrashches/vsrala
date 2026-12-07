from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from workouts.models import PlannedWorkout, Workout, WorkoutFolder

User = get_user_model()


@override_settings(ALLOWED_HOSTS=['*'])
class WorkoutOwnershipTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email='owner@example.com', password='pass12345', is_active=True,
        )
        self.other = User.objects.create_user(
            email='other@example.com', password='pass12345', is_active=True,
        )
        self.owner_folder = WorkoutFolder.objects.create(profile=self.owner, name='Mine')
        self.other_folder = WorkoutFolder.objects.create(profile=self.other, name='Theirs')
        self.owner_workout = Workout.objects.create(
            profile=self.owner,
            folder=self.owner_folder,
            name='Owner VO2',
            description='- 10m 90%',
            duration_seconds=600,
        )
        self.other_workout = Workout.objects.create(
            profile=self.other,
            folder=self.other_folder,
            name='Other VO2',
            description='- 20m 80%',
            duration_seconds=1200,
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)

    @staticmethod
    def _items(payload):
        if isinstance(payload, list):
            return payload
        return payload.get('results') or []

    def test_list_shows_only_own_workouts(self):
        response = self.client.get('/api/workouts/')
        self.assertEqual(response.status_code, 200)
        ids = {item['id'] for item in self._items(response.data)}
        self.assertIn(self.owner_workout.pk, ids)
        self.assertNotIn(self.other_workout.pk, ids)

    def test_list_folders_shows_only_own(self):
        response = self.client.get('/api/workout-folders/')
        self.assertEqual(response.status_code, 200)
        ids = {item['id'] for item in self._items(response.data)}
        self.assertIn(self.owner_folder.pk, ids)
        self.assertNotIn(self.other_folder.pk, ids)

    def test_cannot_get_foreign_workout(self):
        response = self.client.get(f'/api/workouts/{self.other_workout.pk}/')
        self.assertEqual(response.status_code, 404)

    def test_cannot_attach_foreign_folder(self):
        response = self.client.post(
            '/api/workouts/',
            {
                'name': 'Hack',
                'description': '- 5m 70%',
                'folder': self.other_folder.pk,
            },
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_cannot_schedule_foreign_library_workout(self):
        response = self.client.post(
            '/api/plan/workouts/',
            {
                'scheduled_on': '2026-06-01',
                'source_workout_id': self.other_workout.pk,
            },
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            PlannedWorkout.objects.filter(
                profile=self.owner, source_workout=self.other_workout,
            ).exists(),
        )

    def test_create_assigns_current_user(self):
        response = self.client.post(
            '/api/workouts/',
            {'name': 'Solo', 'description': '- 15m Z2'},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        workout = Workout.objects.get(pk=response.data['id'])
        self.assertEqual(workout.profile_id, self.owner.pk)
