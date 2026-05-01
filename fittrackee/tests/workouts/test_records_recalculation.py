import json
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import pytest
from flask import Flask

from fittrackee import db
from fittrackee.users.models import User
from fittrackee.visibility_levels import VisibilityLevel
from fittrackee.workouts.models import Record, Sport, Workout

from ..mixins import ApiTestCaseMixin
from .mixins import WorkoutApiTestCaseMixin


@pytest.mark.disable_autouse_update_records_patch
class TestRecordsRecalculation(WorkoutApiTestCaseMixin):
    """
    Test records recalculation logic using real API endpoints:
    - POST /api/workouts/no_gpx for creating workouts
    - PATCH /api/workouts/<short_id> for updating workouts
    - DELETE /api/workouts/<short_id> for deleting workouts
    """

    @staticmethod
    def _get_record(
        user: User, sport: Sport, record_type: str
    ) -> Optional[Record]:
        """Helper to get a specific record for user and sport."""
        return Record.query.filter_by(
            user_id=user.id,
            sport_id=sport.id,
            record_type=record_type,
        ).first()

    def _assert_record_value(
        self,
        user: User,
        sport: Sport,
        record_type: str,
        expected_value: float,
        workout: Optional[Workout] = None,
    ) -> None:
        """Helper to assert a record has expected value."""
        record = self._get_record(user, sport, record_type)
        assert record is not None, f"Record {record_type} should exist"
        if record_type in ["LD", "AP", "BP"]:
            assert record.value == timedelta(seconds=int(expected_value))
        else:
            assert abs(float(record.value) - expected_value) < 0.001
        if workout:
            assert record.workout_id == workout.id

    def _assert_no_record(
        self, user: User, sport: Sport, record_type: str
    ) -> None:
        """Helper to assert no record exists."""
        record = self._get_record(user, sport, record_type)
        assert record is None, f"Record {record_type} should not exist"

    def test_add_new_workout_updates_records(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that adding a new workout via API creates/updates records."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 15.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )

            assert response.status_code == 201
            data = json.loads(response.data.decode())
            workout = Workout.query.filter_by(
                uuid=data["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(user_1, sport_1_cycling, "FD", 15.0, workout)
            self._assert_record_value(user_1, sport_1_cycling, "LD", 3600.0, workout)
            self._assert_record_value(user_1, sport_1_cycling, "AS", 15.0, workout)
            self._assert_record_value(user_1, sport_1_cycling, "MS", 15.0, workout)

    def test_edit_workout_distance_updates_records(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that editing workout distance via API updates records."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response.status_code == 201
            data = json.loads(response.data.decode())
            workout_short_id = data["data"]["workouts"][0]["id"]
            workout = Workout.query.filter_by(
                uuid=data["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(user_1, sport_1_cycling, "FD", 10.0, workout)

            response = client.patch(
                f"/api/workouts/{workout_short_id}",
                content_type="application/json",
                json={
                    "distance": 20.0,
                    "duration": 3600,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )

            assert response.status_code == 200
            db.session.refresh(workout)

            self._assert_record_value(user_1, sport_1_cycling, "FD", 20.0, workout)
            self._assert_record_value(user_1, sport_1_cycling, "AS", 20.0, workout)

    def test_edit_workout_duration_updates_records(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that editing workout duration via API updates records."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response.status_code == 201
            data = json.loads(response.data.decode())
            workout_short_id = data["data"]["workouts"][0]["id"]
            workout = Workout.query.filter_by(
                uuid=data["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(user_1, sport_1_cycling, "LD", 3600.0, workout)

            response = client.patch(
                f"/api/workouts/{workout_short_id}",
                content_type="application/json",
                json={
                    "distance": 10.0,
                    "duration": 7200,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )

            assert response.status_code == 200
            db.session.refresh(workout)

            self._assert_record_value(user_1, sport_1_cycling, "LD", 7200.0, workout)

    def test_edit_workout_ascent_updates_records(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that editing workout ascent via API updates records."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "ascent": 100.0,
                    "descent": 100.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response.status_code == 201
            data = json.loads(response.data.decode())
            workout_short_id = data["data"]["workouts"][0]["id"]
            workout = Workout.query.filter_by(
                uuid=data["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(user_1, sport_1_cycling, "HA", 100.0, workout)

            response = client.patch(
                f"/api/workouts/{workout_short_id}",
                content_type="application/json",
                json={
                    "ascent": 500.0,
                    "descent": 500.0,
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )

            assert response.status_code == 200
            db.session.refresh(workout)

            self._assert_record_value(user_1, sport_1_cycling, "HA", 500.0, workout)

    def test_delete_current_best_workout_falls_back_to_second_best(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that deleting current best workout via API makes second best the new record."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response1 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response1.status_code == 201
            data1 = json.loads(response1.data.decode())
            workout1_short_id = data1["data"]["workouts"][0]["id"]
            workout1 = Workout.query.filter_by(
                uuid=data1["data"]["workouts"][0]["uuid"]
            ).one()

            response2 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 7200,
                    "distance": 20.0,
                    "workout_date": "2024-01-02 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response2.status_code == 201
            data2 = json.loads(response2.data.decode())
            workout2_short_id = data2["data"]["workouts"][0]["id"]
            workout2 = Workout.query.filter_by(
                uuid=data2["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(user_1, sport_1_cycling, "FD", 20.0, workout2)
            self._assert_record_value(user_1, sport_1_cycling, "LD", 7200.0, workout2)

            response = client.delete(
                f"/api/workouts/{workout2_short_id}",
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )

            assert response.status_code == 204
            db.session.expire_all()

            self._assert_record_value(user_1, sport_1_cycling, "FD", 10.0, workout1)
            self._assert_record_value(user_1, sport_1_cycling, "LD", 3600.0, workout1)

    def test_tied_records_uses_earlier_date(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that tied records use the earlier workout date."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response1 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 20.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response1.status_code == 201
            data1 = json.loads(response1.data.decode())
            workout_early = Workout.query.filter_by(
                uuid=data1["data"]["workouts"][0]["uuid"]
            ).one()

            response2 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 20.0,
                    "workout_date": "2024-01-02 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response2.status_code == 201

            record_fd = self._get_record(user_1, sport_1_cycling, "FD")
            assert record_fd is not None
            assert record_fd.workout_id == workout_early.id

    def test_different_sports_are_isolated(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
        sport_2_running: Sport,
    ) -> None:
        """Test that records for different sports are isolated."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response1 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 30.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response1.status_code == 201
            data1 = json.loads(response1.data.decode())
            cycling_workout = Workout.query.filter_by(
                uuid=data1["data"]["workouts"][0]["uuid"]
            ).one()

            response2 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_2_running.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response2.status_code == 201
            data2 = json.loads(response2.data.decode())
            running_workout = Workout.query.filter_by(
                uuid=data2["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(
                user_1, sport_1_cycling, "FD", 30.0, cycling_workout
            )
            self._assert_record_value(
                user_1, sport_2_running, "FD", 10.0, running_workout
            )

            cycling_record = self._get_record(user_1, sport_1_cycling, "FD")
            running_record = self._get_record(user_1, sport_2_running, "FD")
            assert cycling_record is not None
            assert running_record is not None
            assert cycling_record.sport_id != running_record.sport_id

    def test_private_workout_still_counts_for_owner_records(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that private workouts still count towards owner's records."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response1 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "workout_date": "2024-01-01 10:00",
                    "workout_visibility": "public",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response1.status_code == 201
            data1 = json.loads(response1.data.decode())
            public_workout = Workout.query.filter_by(
                uuid=data1["data"]["workouts"][0]["uuid"]
            ).one()

            response2 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 7200,
                    "distance": 25.0,
                    "workout_date": "2024-01-02 10:00",
                    "workout_visibility": "private",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response2.status_code == 201
            data2 = json.loads(response2.data.decode())
            private_workout = Workout.query.filter_by(
                uuid=data2["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(
                user_1, sport_1_cycling, "FD", 25.0, private_workout
            )
            self._assert_record_value(
                user_1, sport_1_cycling, "LD", 7200.0, private_workout
            )

    def test_edit_workout_to_worse_value_does_not_affect_record(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that editing a workout to a worse value updates records to reflect new best."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response1 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 7200,
                    "distance": 20.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response1.status_code == 201
            data1 = json.loads(response1.data.decode())
            workout1_short_id = data1["data"]["workouts"][0]["id"]
            workout1 = Workout.query.filter_by(
                uuid=data1["data"]["workouts"][0]["uuid"]
            ).one()

            response2 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "workout_date": "2024-01-02 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response2.status_code == 201
            data2 = json.loads(response2.data.decode())
            workout2 = Workout.query.filter_by(
                uuid=data2["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(user_1, sport_1_cycling, "FD", 20.0, workout1)
            self._assert_record_value(user_1, sport_1_cycling, "LD", 7200.0, workout1)

            response = client.patch(
                f"/api/workouts/{workout1_short_id}",
                content_type="application/json",
                json={
                    "distance": 5.0,
                    "duration": 1800,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )

            assert response.status_code == 200
            db.session.expire_all()

            self._assert_record_value(user_1, sport_1_cycling, "FD", 10.0, workout2)
            self._assert_record_value(user_1, sport_1_cycling, "LD", 3600.0, workout2)

    def test_delete_non_record_workout_does_not_change_records(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that deleting a workout that is not a record does not change records."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response1 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 7200,
                    "distance": 30.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response1.status_code == 201
            data1 = json.loads(response1.data.decode())
            record_workout = Workout.query.filter_by(
                uuid=data1["data"]["workouts"][0]["uuid"]
            ).one()

            response2 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "workout_date": "2024-01-02 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response2.status_code == 201
            data2 = json.loads(response2.data.decode())
            non_record_short_id = data2["data"]["workouts"][0]["id"]

            self._assert_record_value(
                user_1, sport_1_cycling, "FD", 30.0, record_workout
            )

            response = client.delete(
                f"/api/workouts/{non_record_short_id}",
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )

            assert response.status_code == 204
            db.session.expire_all()

            self._assert_record_value(
                user_1, sport_1_cycling, "FD", 30.0, record_workout
            )

    def test_pace_records_for_running_sport(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
    ) -> None:
        """Test that pace records (AP, BP) work correctly for running sports."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response1 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_2_running.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response1.status_code == 201
            data1 = json.loads(response1.data.decode())
            workout_slower_pace = Workout.query.filter_by(
                uuid=data1["data"]["workouts"][0]["uuid"]
            ).one()

            response2 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_2_running.id,
                    "duration": 3000,
                    "distance": 10.0,
                    "workout_date": "2024-01-02 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response2.status_code == 201
            data2 = json.loads(response2.data.decode())
            workout_faster_pace = Workout.query.filter_by(
                uuid=data2["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(
                user_1, sport_2_running, "AP", 300.0, workout_faster_pace
            )
            self._assert_record_value(
                user_1, sport_2_running, "BP", 300.0, workout_faster_pace
            )

    def test_change_sport_updates_records_for_both_sports(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
        sport_2_running: Sport,
    ) -> None:
        """Test that changing a workout's sport updates records for both old and new sport."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response1 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 25.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response1.status_code == 201
            data1 = json.loads(response1.data.decode())
            workout_short_id = data1["data"]["workouts"][0]["id"]
            cycling_workout = Workout.query.filter_by(
                uuid=data1["data"]["workouts"][0]["uuid"]
            ).one()

            response2 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 15.0,
                    "workout_date": "2024-01-02 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response2.status_code == 201
            data2 = json.loads(response2.data.decode())
            other_cycling_workout = Workout.query.filter_by(
                uuid=data2["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(
                user_1, sport_1_cycling, "FD", 25.0, cycling_workout
            )

            response = client.patch(
                f"/api/workouts/{workout_short_id}",
                content_type="application/json",
                json={
                    "sport_id": sport_2_running.id,
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )

            assert response.status_code == 200
            db.session.expire_all()

            self._assert_record_value(
                user_1, sport_1_cycling, "FD", 15.0, other_cycling_workout
            )
            db.session.refresh(cycling_workout)
            self._assert_record_value(
                user_1, sport_2_running, "FD", 25.0, cycling_workout
            )

    def test_delete_maximum_speed_record_falls_back_to_second_best(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that deleting current maximum speed workout makes second best the new record."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response1 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response1.status_code == 201
            data1 = json.loads(response1.data.decode())
            workout1 = Workout.query.filter_by(
                uuid=data1["data"]["workouts"][0]["uuid"]
            ).one()

            response2 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 1800,
                    "distance": 10.0,
                    "workout_date": "2024-01-02 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response2.status_code == 201
            data2 = json.loads(response2.data.decode())
            workout2_short_id = data2["data"]["workouts"][0]["id"]
            workout2 = Workout.query.filter_by(
                uuid=data2["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(user_1, sport_1_cycling, "MS", 20.0, workout2)
            self._assert_record_value(user_1, sport_1_cycling, "AS", 20.0, workout2)

            response = client.delete(
                f"/api/workouts/{workout2_short_id}",
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )

            assert response.status_code == 204
            db.session.expire_all()

            self._assert_record_value(user_1, sport_1_cycling, "MS", 10.0, workout1)
            self._assert_record_value(user_1, sport_1_cycling, "AS", 10.0, workout1)

    def test_edit_maximum_speed_to_worse_value_falls_back(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that editing current maximum speed to a worse value updates records to second best."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response1 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 1800,
                    "distance": 10.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response1.status_code == 201
            data1 = json.loads(response1.data.decode())
            workout1_short_id = data1["data"]["workouts"][0]["id"]
            workout1 = Workout.query.filter_by(
                uuid=data1["data"]["workouts"][0]["uuid"]
            ).one()

            response2 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_1_cycling.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "workout_date": "2024-01-02 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response2.status_code == 201
            data2 = json.loads(response2.data.decode())
            workout2 = Workout.query.filter_by(
                uuid=data2["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(user_1, sport_1_cycling, "MS", 20.0, workout1)
            self._assert_record_value(user_1, sport_1_cycling, "AS", 20.0, workout1)

            response = client.patch(
                f"/api/workouts/{workout1_short_id}",
                content_type="application/json",
                json={
                    "distance": 10.0,
                    "duration": 3600,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )

            assert response.status_code == 200
            db.session.expire_all()

            self._assert_record_value(user_1, sport_1_cycling, "MS", 10.0, workout2)
            self._assert_record_value(user_1, sport_1_cycling, "AS", 10.0, workout2)

    def test_delete_best_pace_record_falls_back_to_second_best(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
    ) -> None:
        """Test that deleting current best pace workout makes second best the new record."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response1 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_2_running.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response1.status_code == 201
            data1 = json.loads(response1.data.decode())
            workout_slower_pace = Workout.query.filter_by(
                uuid=data1["data"]["workouts"][0]["uuid"]
            ).one()

            response2 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_2_running.id,
                    "duration": 3000,
                    "distance": 10.0,
                    "workout_date": "2024-01-02 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response2.status_code == 201
            data2 = json.loads(response2.data.decode())
            workout_faster_pace_short_id = data2["data"]["workouts"][0]["id"]
            workout_faster_pace = Workout.query.filter_by(
                uuid=data2["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(
                user_1, sport_2_running, "AP", 300.0, workout_faster_pace
            )
            self._assert_record_value(
                user_1, sport_2_running, "BP", 300.0, workout_faster_pace
            )

            response = client.delete(
                f"/api/workouts/{workout_faster_pace_short_id}",
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )

            assert response.status_code == 204
            db.session.expire_all()

            self._assert_record_value(
                user_1, sport_2_running, "AP", 360.0, workout_slower_pace
            )
            self._assert_record_value(
                user_1, sport_2_running, "BP", 360.0, workout_slower_pace
            )

    def test_edit_best_pace_to_worse_value_falls_back(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
    ) -> None:
        """Test that editing current best pace to a worse value updates records to second best."""
        with app.app_context():
            client, auth_token = self.get_test_client_and_auth_token(
                app, user_1.email
            )

            response1 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_2_running.id,
                    "duration": 3000,
                    "distance": 10.0,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response1.status_code == 201
            data1 = json.loads(response1.data.decode())
            workout_faster_pace_short_id = data1["data"]["workouts"][0]["id"]
            workout_faster_pace = Workout.query.filter_by(
                uuid=data1["data"]["workouts"][0]["uuid"]
            ).one()

            response2 = client.post(
                "/api/workouts/no_gpx",
                content_type="application/json",
                json={
                    "sport_id": sport_2_running.id,
                    "duration": 3600,
                    "distance": 10.0,
                    "workout_date": "2024-01-02 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )
            assert response2.status_code == 201
            data2 = json.loads(response2.data.decode())
            workout_slower_pace = Workout.query.filter_by(
                uuid=data2["data"]["workouts"][0]["uuid"]
            ).one()

            self._assert_record_value(
                user_1, sport_2_running, "AP", 300.0, workout_faster_pace
            )
            self._assert_record_value(
                user_1, sport_2_running, "BP", 300.0, workout_faster_pace
            )

            response = client.patch(
                f"/api/workouts/{workout_faster_pace_short_id}",
                content_type="application/json",
                json={
                    "distance": 10.0,
                    "duration": 3600,
                    "workout_date": "2024-01-01 10:00",
                },
                headers=dict(Authorization=f"Bearer {auth_token}"),
            )

            assert response.status_code == 200
            db.session.expire_all()

            self._assert_record_value(
                user_1, sport_2_running, "AP", 360.0, workout_slower_pace
            )
            self._assert_record_value(
                user_1, sport_2_running, "BP", 360.0, workout_slower_pace
            )
