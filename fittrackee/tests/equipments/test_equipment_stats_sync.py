import json
from datetime import timedelta
from io import BytesIO
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple, Union
from unittest.mock import patch

import pytest
from flask import Flask
from werkzeug.datastructures import FileStorage

from fittrackee import db
from fittrackee.equipments.models import Equipment
from fittrackee.users.models import User
from fittrackee.workouts.models import Sport, Workout
from fittrackee.workouts.services.workout_creation_service import (
    WorkoutCreationService,
)
from fittrackee.workouts.services.workout_update_service import (
    WorkoutUpdateService,
)
from fittrackee.workouts.services.workouts_from_file_creation_service import (
    WorkoutsFromFileCreationService,
)
from fittrackee.workouts.services.workout_from_file import (
    WorkoutGpxService,
    GpxInfo,
)

from ..mixins import ApiTestCaseMixin
from ..workouts.mixins import WorkoutFileMixin, WorkoutGpxInfoMixin

if TYPE_CHECKING:
    from fittrackee.workouts.models import Workout


def assert_equipment_stats_match_workouts(
    equipment: Equipment,
    workouts: List[Workout],
) -> None:
    expected_distance = sum(
        0.0 if w.distance is None else float(w.distance) for w in workouts
    )
    expected_duration = sum((w.duration for w in workouts), timedelta())
    expected_moving = sum(
        (w.moving if w.moving else timedelta() for w in workouts), timedelta()
    )
    expected_workouts = len(workouts)

    assert float(equipment.total_distance) == pytest.approx(
        expected_distance, abs=0.001
    ), (
        f"Equipment total_distance ({equipment.total_distance}) "
        f"does not match workouts sum ({expected_distance})"
    )
    assert equipment.total_duration == expected_duration, (
        f"Equipment total_duration ({equipment.total_duration}) "
        f"does not match workouts sum ({expected_duration})"
    )
    assert equipment.total_moving == expected_moving, (
        f"Equipment total_moving ({equipment.total_moving}) "
        f"does not match workouts sum ({expected_moving})"
    )
    assert equipment.total_workouts == expected_workouts, (
        f"Equipment total_workouts ({equipment.total_workouts}) "
        f"does not match workouts count ({expected_workouts})"
    )


def assert_api_equipment_stats_match_workouts(
    app: Flask,
    auth_token: str,
    equipment: Equipment,
) -> Tuple[Dict, List[Workout]]:
    client = app.test_client()

    equipment_response = client.get(
        f"/api/equipments/{equipment.short_id}",
        headers=dict(Authorization=f"Bearer {auth_token}"),
    )
    assert equipment_response.status_code == 200
    equipment_data = json.loads(equipment_response.data.decode())
    api_equipment = equipment_data["data"]["equipments"][0]

    workouts_response = client.get(
        f"/api/workouts?equipment_id={equipment.short_id}",
        headers=dict(Authorization=f"Bearer {auth_token}"),
    )
    assert workouts_response.status_code == 200
    workouts_data = json.loads(workouts_response.data.decode())
    api_workouts = workouts_data["data"]["workouts"]

    db_workouts = Workout.query.filter(
        Workout.equipments.any(id=equipment.id)
    ).all()

    assert api_equipment["workouts_count"] == len(api_workouts), (
        f"API equipment workouts_count ({api_equipment['workouts_count']}) "
        f"does not match API workouts count ({len(api_workouts)})"
    )
    assert api_equipment["workouts_count"] == len(db_workouts), (
        f"API equipment workouts_count ({api_equipment['workouts_count']}) "
        f"does not match DB workouts count ({len(db_workouts)})"
    )

    api_total_distance = sum(w["distance"] for w in api_workouts if w["distance"])
    api_total_duration = sum(
        _parse_duration(w["duration"]) for w in api_workouts if w["duration"]
    )
    api_total_moving = sum(
        _parse_duration(w["moving"]) for w in api_workouts if w["moving"]
    )

    assert float(api_equipment["total_distance"]) == pytest.approx(
        api_total_distance, abs=0.001
    ), (
        f"API equipment total_distance ({api_equipment['total_distance']}) "
        f"does not match API workouts sum ({api_total_distance})"
    )

    api_total_duration_in_hours = round(api_total_moving.total_seconds() / 3600, 1)
    assert api_equipment["total_duration_in_hours"] == pytest.approx(
        api_total_duration_in_hours, abs=0.1
    ), (
        f"API equipment total_duration_in_hours ({api_equipment['total_duration_in_hours']}) "
        f"does not match API workouts moving sum in hours ({api_total_duration_in_hours})"
    )

    return equipment_data, db_workouts


def _parse_duration(duration_str: str) -> timedelta:
    parts = duration_str.split(":")
    hours = int(parts[0])
    minutes = int(parts[1])
    seconds = int(parts[2])
    return timedelta(hours=hours, minutes=minutes, seconds=seconds)


class TestEquipmentStatsSyncViaServiceLayer(ApiTestCaseMixin, WorkoutGpxInfoMixin):
    def test_01_add_workout_with_equipment_via_service(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        workout_data = {
            "distance": 5.0,
            "duration": 1800,
            "sport_id": sport_2_running.id,
            "workout_date": "2025-02-08 09:00",
            "equipment_ids": [equipment_shoes_user_1.short_id],
        }

        service = WorkoutCreationService(user_1, workout_data)
        service.process()
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        workout = Workout.query.one()

        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, [workout]
        )

        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_shoes_user_1
        )

    def test_02_add_multiple_workouts_with_same_equipment_via_service(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        workout1_data = {
            "distance": 5.0,
            "duration": 1800,
            "sport_id": sport_2_running.id,
            "workout_date": "2025-02-08 09:00",
            "equipment_ids": [equipment_shoes_user_1.short_id],
        }
        service1 = WorkoutCreationService(user_1, workout1_data)
        service1.process()
        db.session.commit()

        workout2_data = {
            "distance": 10.0,
            "duration": 3600,
            "sport_id": sport_2_running.id,
            "workout_date": "2025-02-09 09:00",
            "equipment_ids": [equipment_shoes_user_1.short_id],
        }
        service2 = WorkoutCreationService(user_1, workout2_data)
        service2.process()
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        workouts = Workout.query.order_by(Workout.id).all()

        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, workouts
        )

        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_shoes_user_1
        )

    def test_03_remove_equipment_from_workout_via_update_service(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        workout_data = {
            "distance": 5.0,
            "duration": 1800,
            "sport_id": sport_2_running.id,
            "workout_date": "2025-02-08 09:00",
            "equipment_ids": [equipment_shoes_user_1.short_id],
        }
        service = WorkoutCreationService(user_1, workout_data)
        service.process()
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        workout = Workout.query.one()
        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, [workout]
        )

        update_data = {"equipment_ids": []}
        update_service = WorkoutUpdateService(
            workout=workout,
            data=update_data,
            auth_user=user_1,
        )
        update_service.update()
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, []
        )

        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_shoes_user_1
        )

    def test_04_change_equipment_on_workout_via_update_service(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
        equipment_another_shoes_user_1: Equipment,
    ) -> None:
        workout_data = {
            "distance": 5.0,
            "duration": 1800,
            "sport_id": sport_2_running.id,
            "workout_date": "2025-02-08 09:00",
            "equipment_ids": [equipment_shoes_user_1.short_id],
        }
        service = WorkoutCreationService(user_1, workout_data)
        service.process()
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        db.session.refresh(equipment_another_shoes_user_1)
        workout = Workout.query.one()
        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, [workout]
        )
        assert_equipment_stats_match_workouts(
            equipment_another_shoes_user_1, []
        )

        update_data = {"equipment_ids": [equipment_another_shoes_user_1.short_id]}
        update_service = WorkoutUpdateService(
            workout=workout,
            data=update_data,
            auth_user=user_1,
        )
        update_service.update()
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        db.session.refresh(equipment_another_shoes_user_1)
        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, []
        )
        assert_equipment_stats_match_workouts(
            equipment_another_shoes_user_1, [workout]
        )

        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_shoes_user_1
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_another_shoes_user_1
        )

    def test_05_delete_workout_via_api(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        workout_data = {
            "distance": 5.0,
            "duration": 1800,
            "sport_id": sport_2_running.id,
            "workout_date": "2025-02-08 09:00",
            "equipment_ids": [equipment_shoes_user_1.short_id],
        }
        service = WorkoutCreationService(user_1, workout_data)
        service.process()
        db.session.commit()

        db.session.refresh(equipment_shoes_user_1)
        workout = Workout.query.one()
        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, [workout]
        )

        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )

        delete_response = client.delete(
            f"/api/workouts/{workout.short_id}",
            headers=dict(Authorization=f"Bearer {auth_token}"),
        )
        assert delete_response.status_code == 204

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, []
        )

        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_shoes_user_1
        )


class TestEquipmentStatsSyncViaAPI(ApiTestCaseMixin, WorkoutGpxInfoMixin):
    def test_01_add_workout_with_equipment_via_api(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )

        response = client.post(
            "/api/workouts/no_gpx",
            content_type="application/json",
            json={
                "sport_id": sport_2_running.id,
                "duration": 3600,
                "workout_date": "2025-02-08 09:00",
                "distance": 10.0,
                "equipment_ids": [equipment_shoes_user_1.short_id],
            },
            headers=dict(Authorization=f"Bearer {auth_token}"),
        )

        assert response.status_code == 201

        db.session.refresh(equipment_shoes_user_1)
        workout = Workout.query.one()

        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, [workout]
        )

        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_shoes_user_1
        )

    def test_02_update_workout_equipment_via_patch_api(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
        equipment_another_shoes_user_1: Equipment,
    ) -> None:
        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )

        create_response = client.post(
            "/api/workouts/no_gpx",
            content_type="application/json",
            json={
                "sport_id": sport_2_running.id,
                "duration": 3600,
                "workout_date": "2025-02-08 09:00",
                "distance": 10.0,
                "equipment_ids": [equipment_shoes_user_1.short_id],
            },
            headers=dict(Authorization=f"Bearer {auth_token}"),
        )
        assert create_response.status_code == 201
        create_data = json.loads(create_response.data.decode())
        workout_short_id = create_data["data"]["workouts"][0]["id"]

        db.session.refresh(equipment_shoes_user_1)
        db.session.refresh(equipment_another_shoes_user_1)
        workout = Workout.query.one()
        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, [workout]
        )
        assert_equipment_stats_match_workouts(
            equipment_another_shoes_user_1, []
        )

        patch_response = client.patch(
            f"/api/workouts/{workout_short_id}",
            content_type="application/json",
            json={"equipment_ids": [equipment_another_shoes_user_1.short_id]},
            headers=dict(Authorization=f"Bearer {auth_token}"),
        )
        assert patch_response.status_code == 200

        db.session.refresh(equipment_shoes_user_1)
        db.session.refresh(equipment_another_shoes_user_1)
        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, []
        )
        assert_equipment_stats_match_workouts(
            equipment_another_shoes_user_1, [workout]
        )

        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_shoes_user_1
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_another_shoes_user_1
        )

    def test_03_remove_equipment_via_patch_api(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )

        create_response = client.post(
            "/api/workouts/no_gpx",
            content_type="application/json",
            json={
                "sport_id": sport_2_running.id,
                "duration": 3600,
                "workout_date": "2025-02-08 09:00",
                "distance": 10.0,
                "equipment_ids": [equipment_shoes_user_1.short_id],
            },
            headers=dict(Authorization=f"Bearer {auth_token}"),
        )
        assert create_response.status_code == 201
        create_data = json.loads(create_response.data.decode())
        workout_short_id = create_data["data"]["workouts"][0]["id"]

        db.session.refresh(equipment_shoes_user_1)
        workout = Workout.query.one()
        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, [workout]
        )

        patch_response = client.patch(
            f"/api/workouts/{workout_short_id}",
            content_type="application/json",
            json={"equipment_ids": []},
            headers=dict(Authorization=f"Bearer {auth_token}"),
        )
        assert patch_response.status_code == 200

        db.session.refresh(equipment_shoes_user_1)
        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, []
        )

        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_shoes_user_1
        )


class TestEquipmentStatsSyncWithFileImport(
    ApiTestCaseMixin, WorkoutGpxInfoMixin, WorkoutFileMixin
):
    def test_01_import_gpx_and_bind_equipment_via_service(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
        equipment_bike_user_1: Equipment,
    ) -> None:
        gpx_content = """<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="FitTrackee Test">
  <metadata>
    <time>2018-03-13T12:44:45Z</time>
  </metadata>
  <trk>
    <trkseg>
      <trkpt lat="44.67822" lon="6.07355">
        <ele>998.0</ele>
        <time>2018-03-13T12:44:45Z</time>
      </trkpt>
      <trkpt lat="44.68095" lon="6.07442">
        <ele>975.0</ele>
        <time>2018-03-13T12:48:55Z</time>
      </trkpt>
    </trkseg>
  </trk>
</gpx>"""

        gpx_file_storage = FileStorage(
            filename="test.gpx",
            stream=BytesIO(gpx_content.encode()),
        )

        service = WorkoutsFromFileCreationService(
            auth_user=user_1,
            file=gpx_file_storage,
            workouts_data={
                "sport_id": sport_1_cycling.id,
                "equipment_ids": [equipment_bike_user_1.short_id],
            },
        )

        with patch.object(
            WorkoutGpxService, "get_gpx_info"
        ) as get_gpx_info_mock:
            get_gpx_info_mock.return_value = (
                self.generate_get_gpx_info_return_value({
                    "duration": 250.0,
                    "distance": 0.32,
                    "moving_time": 250.0,
                    "stopped_time": 0.0,
                })
            )
            service.create()
            db.session.commit()

        db.session.refresh(equipment_bike_user_1)
        workout = Workout.query.one()

        assert_equipment_stats_match_workouts(
            equipment_bike_user_1, [workout]
        )

        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_bike_user_1
        )

    def test_02_import_gpx_then_bind_equipment_later(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
        equipment_bike_user_1: Equipment,
    ) -> None:
        gpx_content = """<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="FitTrackee Test">
  <metadata>
    <time>2018-03-13T12:44:45Z</time>
  </metadata>
  <trk>
    <trkseg>
      <trkpt lat="44.67822" lon="6.07355">
        <ele>998.0</ele>
        <time>2018-03-13T12:44:45Z</time>
      </trkpt>
      <trkpt lat="44.68095" lon="6.07442">
        <ele>975.0</ele>
        <time>2018-03-13T12:48:55Z</time>
      </trkpt>
    </trkseg>
  </trk>
</gpx>"""

        gpx_file_storage = FileStorage(
            filename="test.gpx",
            stream=BytesIO(gpx_content.encode()),
        )

        service = WorkoutsFromFileCreationService(
            auth_user=user_1,
            file=gpx_file_storage,
            workouts_data={
                "sport_id": sport_1_cycling.id,
            },
        )

        with patch.object(
            WorkoutGpxService, "get_gpx_info"
        ) as get_gpx_info_mock:
            get_gpx_info_mock.return_value = (
                self.generate_get_gpx_info_return_value({
                    "duration": 250.0,
                    "distance": 0.32,
                    "moving_time": 250.0,
                    "stopped_time": 0.0,
                })
            )
            service.create()
            db.session.commit()

        db.session.refresh(equipment_bike_user_1)
        workout = Workout.query.one()

        assert_equipment_stats_match_workouts(
            equipment_bike_user_1, []
        )

        update_data = {"equipment_ids": [equipment_bike_user_1.short_id]}
        update_service = WorkoutUpdateService(
            workout=workout,
            data=update_data,
            auth_user=user_1,
        )
        update_service.update()
        db.session.commit()

        db.session.refresh(equipment_bike_user_1)
        assert_equipment_stats_match_workouts(
            equipment_bike_user_1, [workout]
        )

        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_bike_user_1
        )

    def test_03_import_fit_and_bind_equipment_via_service(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
        equipment_bike_user_1: Equipment,
    ) -> None:
        fit_file_storage = self.get_file_storage(app, "example.fit")

        service = WorkoutsFromFileCreationService(
            auth_user=user_1,
            file=fit_file_storage,
            workouts_data={
                "sport_id": sport_1_cycling.id,
                "equipment_ids": [equipment_bike_user_1.short_id],
            },
        )
        service.create()
        db.session.commit()

        db.session.refresh(equipment_bike_user_1)
        workout = Workout.query.one()

        assert_equipment_stats_match_workouts(
            equipment_bike_user_1, [workout]
        )

        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_bike_user_1
        )

    def test_04_import_zip_archive_and_bind_equipment_via_service(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
        equipment_bike_user_1: Equipment,
    ) -> None:
        zip_file_storage = self.get_file_storage(app, "gpx_test.zip")

        service = WorkoutsFromFileCreationService(
            auth_user=user_1,
            file=zip_file_storage,
            workouts_data={
                "sport_id": sport_1_cycling.id,
                "equipment_ids": [equipment_bike_user_1.short_id],
            },
        )
        service.create()
        db.session.commit()

        db.session.refresh(equipment_bike_user_1)
        workouts = Workout.query.all()
        assert len(workouts) == 3

        assert_equipment_stats_match_workouts(
            equipment_bike_user_1, workouts
        )

        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_bike_user_1
        )


class TestEquipmentStatsSyncEdgeCases(ApiTestCaseMixin, WorkoutGpxInfoMixin):
    def test_01_multiple_equipments_on_same_workout(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
        equipment_bike_user_1: Equipment,
        equipment_misc_1_user_1: Equipment,
    ) -> None:
        workout_data = {
            "distance": 20.0,
            "duration": 3600,
            "sport_id": sport_1_cycling.id,
            "workout_date": "2025-02-08 09:00",
            "equipment_ids": [
                equipment_bike_user_1.short_id,
                equipment_misc_1_user_1.short_id,
            ],
        }

        service = WorkoutCreationService(user_1, workout_data)
        service.process()
        db.session.commit()

        db.session.refresh(equipment_bike_user_1)
        db.session.refresh(equipment_misc_1_user_1)
        workout = Workout.query.one()

        assert_equipment_stats_match_workouts(
            equipment_bike_user_1, [workout]
        )
        assert_equipment_stats_match_workouts(
            equipment_misc_1_user_1, [workout]
        )

        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_bike_user_1
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_misc_1_user_1
        )

    def test_02_remove_one_equipment_from_multiple(
        self,
        app: Flask,
        user_1: User,
        sport_1_cycling: Sport,
        equipment_bike_user_1: Equipment,
        equipment_misc_1_user_1: Equipment,
    ) -> None:
        workout_data = {
            "distance": 20.0,
            "duration": 3600,
            "sport_id": sport_1_cycling.id,
            "workout_date": "2025-02-08 09:00",
            "equipment_ids": [
                equipment_bike_user_1.short_id,
                equipment_misc_1_user_1.short_id,
            ],
        }

        service = WorkoutCreationService(user_1, workout_data)
        service.process()
        db.session.commit()

        db.session.refresh(equipment_bike_user_1)
        db.session.refresh(equipment_misc_1_user_1)
        workout = Workout.query.one()

        assert_equipment_stats_match_workouts(
            equipment_bike_user_1, [workout]
        )
        assert_equipment_stats_match_workouts(
            equipment_misc_1_user_1, [workout]
        )

        update_data = {"equipment_ids": [equipment_bike_user_1.short_id]}
        update_service = WorkoutUpdateService(
            workout=workout,
            data=update_data,
            auth_user=user_1,
        )
        update_service.update()
        db.session.commit()

        db.session.refresh(equipment_bike_user_1)
        db.session.refresh(equipment_misc_1_user_1)
        assert_equipment_stats_match_workouts(
            equipment_bike_user_1, [workout]
        )
        assert_equipment_stats_match_workouts(
            equipment_misc_1_user_1, []
        )

        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_bike_user_1
        )
        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_misc_1_user_1
        )

    def test_03_equipment_shared_by_multiple_workouts_delete_one(
        self,
        app: Flask,
        user_1: User,
        sport_2_running: Sport,
        equipment_shoes_user_1: Equipment,
    ) -> None:
        client, auth_token = self.get_test_client_and_auth_token(
            app, user_1.email
        )

        create_response1 = client.post(
            "/api/workouts/no_gpx",
            content_type="application/json",
            json={
                "sport_id": sport_2_running.id,
                "duration": 1800,
                "workout_date": "2025-02-08 09:00",
                "distance": 5.0,
                "equipment_ids": [equipment_shoes_user_1.short_id],
            },
            headers=dict(Authorization=f"Bearer {auth_token}"),
        )
        assert create_response1.status_code == 201
        create_data1 = json.loads(create_response1.data.decode())
        workout1_short_id = create_data1["data"]["workouts"][0]["id"]

        create_response2 = client.post(
            "/api/workouts/no_gpx",
            content_type="application/json",
            json={
                "sport_id": sport_2_running.id,
                "duration": 3600,
                "workout_date": "2025-02-09 09:00",
                "distance": 10.0,
                "equipment_ids": [equipment_shoes_user_1.short_id],
            },
            headers=dict(Authorization=f"Bearer {auth_token}"),
        )
        assert create_response2.status_code == 201

        db.session.refresh(equipment_shoes_user_1)
        workouts = Workout.query.order_by(Workout.id).all()
        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, workouts
        )

        delete_response = client.delete(
            f"/api/workouts/{workout1_short_id}",
            headers=dict(Authorization=f"Bearer {auth_token}"),
        )
        assert delete_response.status_code == 204

        db.session.refresh(equipment_shoes_user_1)
        remaining_workouts = Workout.query.all()
        assert_equipment_stats_match_workouts(
            equipment_shoes_user_1, remaining_workouts
        )

        assert_api_equipment_stats_match_workouts(
            app, auth_token, equipment_shoes_user_1
        )
