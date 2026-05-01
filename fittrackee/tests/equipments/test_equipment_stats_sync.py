from datetime import timedelta
from typing import TYPE_CHECKING, List, Optional

import pytest
from flask import Flask

from fittrackee import db
from fittrackee.equipments.models import Equipment, EquipmentType
from fittrackee.users.models import User
from fittrackee.workouts.models import Sport, Workout

if TYPE_CHECKING:
    from fittrackee.workouts.models import Workout


def assert_equipment_stats(
    equipment: Equipment,
    expected_distance: float,
    expected_duration: timedelta,
    expected_moving: timedelta,
    expected_workouts: int,
) -> None:
    assert equipment.total_distance == expected_distance, (
        f"Expected total_distance={expected_distance}, "
        f"got {equipment.total_distance}"
    )
    assert equipment.total_duration == expected_duration, (
        f"Expected total_duration={expected_duration}, "
        f"got {equipment.total_duration}"
    )
    assert equipment.total_moving == expected_moving, (
        f"Expected total_moving={expected_moving}, "
        f"got {equipment.total_moving}"
    )
    assert equipment.total_workouts == expected_workouts, (
        f"Expected total_workouts={expected_workouts}, "
        f"got {equipment.total_workouts}"
    )


def create_workout_without_file(
    user: User,
    sport: Sport,
    distance: float,
    duration_seconds: int,
    equipments: Optional[List[Equipment]] = None,
) -> Workout:
    workout = Workout(
        user_id=user.id,
        sport_id=sport.id,
        distance=distance,
        duration=timedelta(seconds=duration_seconds),
        moving=timedelta(seconds=duration_seconds),
    )
    db.session.add(workout)
    db.session.flush()
    if equipments:
        workout.equipments = equipments
    db.session.commit()
    return workout


class TestEquipmentStatsSync:
    def test_01_add_workout_with_equipment(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=0.0,
            expected_duration=timedelta(),
            expected_moving=timedelta(),
            expected_workouts=0,
        )

        workout = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=5.0,
            duration_seconds=1800,
            equipments=[equipment_shoes_user_1],
        )

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=5.0,
            expected_duration=timedelta(seconds=1800),
            expected_moving=timedelta(seconds=1800),
            expected_workouts=1,
        )

    def test_02_add_multiple_workouts_with_same_equipment(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        workout1 = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=5.0,
            duration_seconds=1800,
            equipments=[equipment_shoes_user_1],
        )

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=5.0,
            expected_duration=timedelta(seconds=1800),
            expected_moving=timedelta(seconds=1800),
            expected_workouts=1,
        )

        workout2 = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=10.0,
            duration_seconds=3600,
            equipments=[equipment_shoes_user_1],
        )

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=15.0,
            expected_duration=timedelta(seconds=5400),
            expected_moving=timedelta(seconds=5400),
            expected_workouts=2,
        )

    def test_03_remove_equipment_from_workout(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        workout = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=5.0,
            duration_seconds=1800,
            equipments=[equipment_shoes_user_1],
        )

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=5.0,
            expected_duration=timedelta(seconds=1800),
            expected_moving=timedelta(seconds=1800),
            expected_workouts=1,
        )

        workout.equipments = []
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=0.0,
            expected_duration=timedelta(),
            expected_moving=timedelta(),
            expected_workouts=0,
        )

    def test_04_change_equipment_on_workout(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
        equipment_another_shoes_user_1: Equipment,
    ) -> None:
        workout = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=5.0,
            duration_seconds=1800,
            equipments=[equipment_shoes_user_1],
        )

        db.session.refresh(equipment_shoes_user_1)
        db.session.refresh(equipment_another_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=5.0,
            expected_duration=timedelta(seconds=1800),
            expected_moving=timedelta(seconds=1800),
            expected_workouts=1,
        )
        assert_equipment_stats(
            equipment_another_shoes_user_1,
            expected_distance=0.0,
            expected_duration=timedelta(),
            expected_moving=timedelta(),
            expected_workouts=0,
        )

        workout.equipments = [equipment_another_shoes_user_1]
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        db.session.refresh(equipment_another_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=0.0,
            expected_duration=timedelta(),
            expected_moving=timedelta(),
            expected_workouts=0,
        )
        assert_equipment_stats(
            equipment_another_shoes_user_1,
            expected_distance=5.0,
            expected_duration=timedelta(seconds=1800),
            expected_moving=timedelta(seconds=1800),
            expected_workouts=1,
        )

    def test_05_delete_workout_with_equipment(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        workout = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=5.0,
            duration_seconds=1800,
            equipments=[equipment_shoes_user_1],
        )

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=5.0,
            expected_duration=timedelta(seconds=1800),
            expected_moving=timedelta(seconds=1800),
            expected_workouts=1,
        )

        workout.equipments = []
        db.session.flush()
        db.session.delete(workout)
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=0.0,
            expected_duration=timedelta(),
            expected_moving=timedelta(),
            expected_workouts=0,
        )

    def test_06_multiple_equipments_on_same_workout(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
        equipment_bike_user_1: Equipment,
        equipment_misc_1_user_1: Equipment,
    ) -> None:
        workout = create_workout_without_file(
            user_1,
            sport_1_cycling,
            distance=20.0,
            duration_seconds=3600,
            equipments=[equipment_bike_user_1, equipment_misc_1_user_1],
        )

        db.session.refresh(equipment_bike_user_1)
        db.session.refresh(equipment_misc_1_user_1)
        assert_equipment_stats(
            equipment_bike_user_1,
            expected_distance=20.0,
            expected_duration=timedelta(seconds=3600),
            expected_moving=timedelta(seconds=3600),
            expected_workouts=1,
        )
        assert_equipment_stats(
            equipment_misc_1_user_1,
            expected_distance=20.0,
            expected_duration=timedelta(seconds=3600),
            expected_moving=timedelta(seconds=3600),
            expected_workouts=1,
        )

    def test_07_remove_one_equipment_from_multiple(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
        equipment_bike_user_1: Equipment,
        equipment_misc_1_user_1: Equipment,
    ) -> None:
        workout = create_workout_without_file(
            user_1,
            sport_1_cycling,
            distance=20.0,
            duration_seconds=3600,
            equipments=[equipment_bike_user_1, equipment_misc_1_user_1],
        )

        db.session.refresh(equipment_bike_user_1)
        db.session.refresh(equipment_misc_1_user_1)
        assert_equipment_stats(
            equipment_bike_user_1,
            expected_distance=20.0,
            expected_duration=timedelta(seconds=3600),
            expected_moving=timedelta(seconds=3600),
            expected_workouts=1,
        )
        assert_equipment_stats(
            equipment_misc_1_user_1,
            expected_distance=20.0,
            expected_duration=timedelta(seconds=3600),
            expected_moving=timedelta(seconds=3600),
            expected_workouts=1,
        )

        workout.equipments = [equipment_bike_user_1]
        db.session.commit()

        db.session.refresh(equipment_bike_user_1)
        db.session.refresh(equipment_misc_1_user_1)
        assert_equipment_stats(
            equipment_bike_user_1,
            expected_distance=20.0,
            expected_duration=timedelta(seconds=3600),
            expected_moving=timedelta(seconds=3600),
            expected_workouts=1,
        )
        assert_equipment_stats(
            equipment_misc_1_user_1,
            expected_distance=0.0,
            expected_duration=timedelta(),
            expected_moving=timedelta(),
            expected_workouts=0,
        )

    def test_08_add_equipment_to_existing_workout(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
        equipment_bike_user_1: Equipment,
        equipment_misc_1_user_1: Equipment,
    ) -> None:
        workout = create_workout_without_file(
            user_1,
            sport_1_cycling,
            distance=20.0,
            duration_seconds=3600,
            equipments=[equipment_bike_user_1],
        )

        db.session.refresh(equipment_bike_user_1)
        db.session.refresh(equipment_misc_1_user_1)
        assert_equipment_stats(
            equipment_bike_user_1,
            expected_distance=20.0,
            expected_duration=timedelta(seconds=3600),
            expected_moving=timedelta(seconds=3600),
            expected_workouts=1,
        )
        assert_equipment_stats(
            equipment_misc_1_user_1,
            expected_distance=0.0,
            expected_duration=timedelta(),
            expected_moving=timedelta(),
            expected_workouts=0,
        )

        workout.equipments = [equipment_bike_user_1, equipment_misc_1_user_1]
        db.session.commit()

        db.session.refresh(equipment_bike_user_1)
        db.session.refresh(equipment_misc_1_user_1)
        assert_equipment_stats(
            equipment_bike_user_1,
            expected_distance=20.0,
            expected_duration=timedelta(seconds=3600),
            expected_moving=timedelta(seconds=3600),
            expected_workouts=1,
        )
        assert_equipment_stats(
            equipment_misc_1_user_1,
            expected_distance=20.0,
            expected_duration=timedelta(seconds=3600),
            expected_moving=timedelta(seconds=3600),
            expected_workouts=1,
        )

    def test_09_equipment_shared_by_multiple_workouts(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        workout1 = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=5.0,
            duration_seconds=1800,
            equipments=[equipment_shoes_user_1],
        )

        workout2 = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=10.0,
            duration_seconds=3600,
            equipments=[equipment_shoes_user_1],
        )

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=15.0,
            expected_duration=timedelta(seconds=5400),
            expected_moving=timedelta(seconds=5400),
            expected_workouts=2,
        )

        workout1.equipments = []
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=10.0,
            expected_duration=timedelta(seconds=3600),
            expected_moving=timedelta(seconds=3600),
            expected_workouts=1,
        )

    def test_10_delete_one_workout_from_multiple(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        workout1 = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=5.0,
            duration_seconds=1800,
            equipments=[equipment_shoes_user_1],
        )

        workout2 = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=10.0,
            duration_seconds=3600,
            equipments=[equipment_shoes_user_1],
        )

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=15.0,
            expected_duration=timedelta(seconds=5400),
            expected_moving=timedelta(seconds=5400),
            expected_workouts=2,
        )

        workout1.equipments = []
        db.session.flush()
        db.session.delete(workout1)
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=10.0,
            expected_duration=timedelta(seconds=3600),
            expected_moving=timedelta(seconds=3600),
            expected_workouts=1,
        )

    def test_11_update_workout_distance_without_changing_equipment(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        workout = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=5.0,
            duration_seconds=1800,
            equipments=[equipment_shoes_user_1],
        )

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=5.0,
            expected_duration=timedelta(seconds=1800),
            expected_moving=timedelta(seconds=1800),
            expected_workouts=1,
        )

        workout.distance = 10.0
        workout.duration = timedelta(seconds=3600)
        workout.moving = timedelta(seconds=3600)
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=10.0,
            expected_duration=timedelta(seconds=3600),
            expected_moving=timedelta(seconds=3600),
            expected_workouts=1,
        )

    def test_12_update_workout_and_change_equipment_at_same_time(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
        equipment_another_shoes_user_1: Equipment,
    ) -> None:
        workout = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=5.0,
            duration_seconds=1800,
            equipments=[equipment_shoes_user_1],
        )

        db.session.refresh(equipment_shoes_user_1)
        db.session.refresh(equipment_another_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=5.0,
            expected_duration=timedelta(seconds=1800),
            expected_moving=timedelta(seconds=1800),
            expected_workouts=1,
        )
        assert_equipment_stats(
            equipment_another_shoes_user_1,
            expected_distance=0.0,
            expected_duration=timedelta(),
            expected_moving=timedelta(),
            expected_workouts=0,
        )

        workout.equipments = [equipment_another_shoes_user_1]
        workout.distance = 10.0
        workout.duration = timedelta(seconds=3600)
        workout.moving = timedelta(seconds=3600)
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        db.session.refresh(equipment_another_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=0.0,
            expected_duration=timedelta(),
            expected_moving=timedelta(),
            expected_workouts=0,
        )
        assert_equipment_stats(
            equipment_another_shoes_user_1,
            expected_distance=10.0,
            expected_duration=timedelta(seconds=3600),
            expected_moving=timedelta(seconds=3600),
            expected_workouts=1,
        )

    def test_13_equipment_shared_by_multiple_workouts_update_one(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        workout1 = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=5.0,
            duration_seconds=1800,
            equipments=[equipment_shoes_user_1],
        )

        workout2 = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=10.0,
            duration_seconds=3600,
            equipments=[equipment_shoes_user_1],
        )

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=15.0,
            expected_duration=timedelta(seconds=5400),
            expected_moving=timedelta(seconds=5400),
            expected_workouts=2,
        )

        workout1.distance = 8.0
        workout1.duration = timedelta(seconds=2700)
        workout1.moving = timedelta(seconds=2700)
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=18.0,
            expected_duration=timedelta(seconds=6300),
            expected_moving=timedelta(seconds=6300),
            expected_workouts=2,
        )

    def test_14_add_equipment_to_workout_created_without_equipment(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        workout = create_workout_without_file(
            user_1,
            sport_2_running,
            distance=5.0,
            duration_seconds=1800,
            equipments=None,
        )

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=0.0,
            expected_duration=timedelta(),
            expected_moving=timedelta(),
            expected_workouts=0,
        )

        workout.equipments = [equipment_shoes_user_1]
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats(
            equipment_shoes_user_1,
            expected_distance=5.0,
            expected_duration=timedelta(seconds=1800),
            expected_moving=timedelta(seconds=1800),
            expected_workouts=1,
        )
