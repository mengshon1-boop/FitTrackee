import json
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import pytest
from flask import Flask

from fittrackee import db
from fittrackee.users.models import User
from fittrackee.visibility_levels import VisibilityLevel
from fittrackee.workouts.models import Record, Sport, Workout, update_records

from ..mixins import ApiTestCaseMixin
from .mixins import WorkoutApiTestCaseMixin


@pytest.mark.disable_autouse_update_records_patch
class TestRecordsRecalculation(ApiTestCaseMixin, WorkoutApiTestCaseMixin):
    """
    Test records recalculation logic for various scenarios:
    - Adding new workout
    - Editing workout (distance/duration/ascent)
    - Deleting current best workout (should fallback to second best)
    - Tied records
    - Different sport isolation
    - Private workout visibility (should not affect owner's records)
    """

    @staticmethod
    def _create_workout(
        user: User,
        sport: Sport,
        distance: float,
        duration_seconds: int,
        workout_date: Optional[datetime] = None,
        ascent: Optional[float] = None,
    ) -> Workout:
        """Helper to create a workout with given parameters."""
        workout = Workout(
            user_id=user.id,
            sport_id=sport.id,
            workout_date=workout_date
            or datetime(2024, 1, 1, tzinfo=timezone.utc),
            distance=distance,
            duration=timedelta(seconds=duration_seconds),
        )
        workout.moving = workout.duration
        workout.pauses = timedelta(seconds=0)
        if duration_seconds > 0:
            workout.ave_speed = float(distance) / (duration_seconds / 3600)
            workout.max_speed = workout.ave_speed
        if ascent is not None:
            workout.ascent = ascent
            workout.descent = ascent
        db.session.add(workout)
        db.session.flush()
        return workout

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

    def test_add_new_workout_updates_records(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that adding a new workout creates/updates records."""
        with app.app_context():
            workout = self._create_workout(
                user_1, sport_1_cycling, distance=15.0, duration_seconds=3600
            )
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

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
        """Test that editing workout distance updates records."""
        with app.app_context():
            workout1 = self._create_workout(
                user_1, sport_1_cycling, distance=10.0, duration_seconds=3600
            )
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )

            self._assert_record_value(user_1, sport_1_cycling, "FD", 10.0, workout1)

            workout1.distance = 20.0
            workout1.ave_speed = 20.0
            workout1.max_speed = 20.0
            db.session.flush()
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

            self._assert_record_value(user_1, sport_1_cycling, "FD", 20.0, workout1)
            self._assert_record_value(user_1, sport_1_cycling, "AS", 20.0, workout1)

    def test_edit_workout_duration_updates_records(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that editing workout duration updates records."""
        with app.app_context():
            workout1 = self._create_workout(
                user_1, sport_1_cycling, distance=10.0, duration_seconds=3600
            )
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )

            self._assert_record_value(user_1, sport_1_cycling, "LD", 3600.0, workout1)

            workout1.duration = timedelta(seconds=7200)
            workout1.moving = timedelta(seconds=7200)
            db.session.flush()
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

            self._assert_record_value(user_1, sport_1_cycling, "LD", 7200.0, workout1)

    def test_edit_workout_ascent_updates_records(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that editing workout ascent updates records."""
        with app.app_context():
            workout1 = self._create_workout(
                user_1,
                sport_1_cycling,
                distance=10.0,
                duration_seconds=3600,
                ascent=100.0,
            )
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )

            self._assert_record_value(user_1, sport_1_cycling, "HA", 100.0, workout1)

            workout1.ascent = 500.0
            db.session.flush()
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

            self._assert_record_value(user_1, sport_1_cycling, "HA", 500.0, workout1)

    def test_delete_current_best_workout_falls_back_to_second_best(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
    ) -> None:
        """Test that deleting current best workout makes second best the new record."""
        with app.app_context():
            workout1 = self._create_workout(
                user_1,
                sport_1_cycling,
                distance=10.0,
                duration_seconds=3600,
                workout_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
            )
            workout2 = self._create_workout(
                user_1,
                sport_1_cycling,
                distance=20.0,
                duration_seconds=7200,
                workout_date=datetime(2024, 1, 2, tzinfo=timezone.utc),
            )
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

            self._assert_record_value(user_1, sport_1_cycling, "FD", 20.0, workout2)
            self._assert_record_value(user_1, sport_1_cycling, "LD", 7200.0, workout2)

            db.session.delete(workout2)
            db.session.flush()

            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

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
            workout_early = self._create_workout(
                user_1,
                sport_1_cycling,
                distance=20.0,
                duration_seconds=3600,
                workout_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
            )
            workout_late = self._create_workout(
                user_1,
                sport_1_cycling,
                distance=20.0,
                duration_seconds=3600,
                workout_date=datetime(2024, 1, 2, tzinfo=timezone.utc),
            )
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

            record_fd = self._get_record(user_1, sport_1_cycling, "FD")
            assert record_fd is not None
            assert record_fd.workout_id == workout_early.id
            assert record_fd.workout_date == workout_early.workout_date

    def test_different_sports_are_isolated(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
        sport_2_running: Sport,
    ) -> None:
        """Test that records for different sports are isolated."""
        with app.app_context():
            cycling_workout = self._create_workout(
                user_1, sport_1_cycling, distance=30.0, duration_seconds=3600
            )
            running_workout = self._create_workout(
                user_1, sport_2_running, distance=10.0, duration_seconds=3600
            )
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            update_records(
                user_1.id,
                sport_2_running.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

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
            public_workout = self._create_workout(
                user_1, sport_1_cycling, distance=10.0, duration_seconds=3600
            )
            public_workout.workout_visibility = VisibilityLevel.PUBLIC

            private_workout = self._create_workout(
                user_1, sport_1_cycling, distance=25.0, duration_seconds=7200
            )
            private_workout.workout_visibility = VisibilityLevel.PRIVATE

            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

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
        """Test that editing a workout to a worse value does not affect the record if another workout is better."""
        with app.app_context():
            workout1 = self._create_workout(
                user_1,
                sport_1_cycling,
                distance=20.0,
                duration_seconds=7200,
                workout_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
            )
            workout2 = self._create_workout(
                user_1,
                sport_1_cycling,
                distance=10.0,
                duration_seconds=3600,
                workout_date=datetime(2024, 1, 2, tzinfo=timezone.utc),
            )
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

            self._assert_record_value(user_1, sport_1_cycling, "FD", 20.0, workout1)
            self._assert_record_value(user_1, sport_1_cycling, "LD", 7200.0, workout1)

            workout1.distance = 5.0
            workout1.duration = timedelta(seconds=1800)
            workout1.moving = timedelta(seconds=1800)
            db.session.flush()
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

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
            record_workout = self._create_workout(
                user_1,
                sport_1_cycling,
                distance=30.0,
                duration_seconds=7200,
                workout_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
            )
            non_record_workout = self._create_workout(
                user_1,
                sport_1_cycling,
                distance=10.0,
                duration_seconds=3600,
                workout_date=datetime(2024, 1, 2, tzinfo=timezone.utc),
            )
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

            self._assert_record_value(
                user_1, sport_1_cycling, "FD", 30.0, record_workout
            )

            db.session.delete(non_record_workout)
            db.session.flush()
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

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
            workout_slower_pace = self._create_workout(
                user_1,
                sport_2_running,
                distance=10.0,
                duration_seconds=3600,
                workout_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
            )
            workout_slower_pace.ave_pace = timedelta(minutes=6, seconds=0)
            workout_slower_pace.best_pace = timedelta(minutes=5, seconds=0)

            workout_faster_pace = self._create_workout(
                user_1,
                sport_2_running,
                distance=10.0,
                duration_seconds=3000,
                workout_date=datetime(2024, 1, 2, tzinfo=timezone.utc),
            )
            workout_faster_pace.ave_pace = timedelta(minutes=5, seconds=0)
            workout_faster_pace.best_pace = timedelta(minutes=4, seconds=0)

            update_records(
                user_1.id,
                sport_2_running.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

            self._assert_record_value(
                user_1, sport_2_running, "AP", 300.0, workout_faster_pace
            )
            self._assert_record_value(
                user_1, sport_2_running, "BP", 240.0, workout_faster_pace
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
            cycling_workout = self._create_workout(
                user_1,
                sport_1_cycling,
                distance=25.0,
                duration_seconds=3600,
                workout_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
            )
            other_cycling_workout = self._create_workout(
                user_1,
                sport_1_cycling,
                distance=15.0,
                duration_seconds=3600,
                workout_date=datetime(2024, 1, 2, tzinfo=timezone.utc),
            )
            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )

            self._assert_record_value(
                user_1, sport_1_cycling, "FD", 25.0, cycling_workout
            )

            cycling_workout.sport_id = sport_2_running.id
            db.session.flush()

            update_records(
                user_1.id,
                sport_1_cycling.id,
                db.session.connection(),
                db.session,
            )
            update_records(
                user_1.id,
                sport_2_running.id,
                db.session.connection(),
                db.session,
            )
            db.session.commit()

            self._assert_record_value(
                user_1, sport_1_cycling, "FD", 15.0, other_cycling_workout
            )
            self._assert_record_value(
                user_1, sport_2_running, "FD", 25.0, cycling_workout
            )
