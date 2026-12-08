"""Builders for realistic library models, shared by the tool tests."""

from datetime import datetime, timedelta, timezone

from tfnsw_trip_planner.models import Coordinate, Journey, Leg, Location
from tfnsw_trip_planner.models.enums import LocationType, TransportMode
from tfnsw_trip_planner.models.service_alert import ServiceAlert
from tfnsw_trip_planner.models.stop import Stop
from tfnsw_trip_planner.models.stop_event import StopEvent
from tfnsw_trip_planner.models.transport import Transport


def make_location(name="Circular Quay", loc_id="10101331", match_quality=987):
    return Location(
        id=loc_id,
        name=name,
        type=LocationType.STOP,
        coord=Coordinate(latitude=-33.8613, longitude=151.2107),
        modes=[1, 9],
        match_quality=match_quality,
        is_best=True,
        parent=None,
        building_number="",
        street_name="",
        properties={},
        distance=None,
    )


def make_stop_event(dep=None, dep_est=None, number="T4", name="Sydney Trains Network"):
    transport = make_transport(number=number)
    transport.name = name
    return StopEvent(
        location=make_stop(),
        transportation=transport,
        departure_planned=dep,
        departure_estimated=dep_est,
        onwards_locations=[{"properties": dict(REAL_STOP_JUNK)}],
    )


def make_alert_line(number, name=None):
    # Real shape: every affected line is a whole object, and trip-level alerts
    # ("Running late", "Cancelled") embed the full timetable of the trip.
    return {
        "id": f"nsw:020{number}: :H:",
        "name": name or f"Sydney Trains Network {number}",
        "number": number,
        "description": "City to Parramatta or Leppington",
        "product": {"id": 1, "class": 1, "iconId": 1},
        "operator": {"id": "x0001", "name": "Sydney Trains"},
        "destination": {"name": "Parramatta Station", "type": "stop"},
        "trips": [
            {
                "tripCode": 1478,
                "stops": [
                    {"id": f"1010110{i}", "name": f"Station {i}, Platform 1", "type": "stop"}
                    for i in range(20)
                ],
            }
        ],
    }


def make_alert_stop(name):
    return {
        "id": "213510",
        "isGlobalId": True,
        "name": name,
        "type": "stop",
        "parent": {"id": "placeID:95356003:1", "name": "Strathfield", "type": "locality"},
        "properties": {"stopId": "10101206"},
    }


def make_alert(lines=(), stops=()):
    return ServiceAlert(
        subtitle="Station Update - Central",
        url="https://transportnsw.info/alerts/details#/ems-59309",
        last_modification=at(9, 30),
        affected_stops=list(stops),
        affected_lines=list(lines),
    )


def make_nearby(name="Exit 2: Eddy Ave", draw_class="EntryExit", description="2", distance=19):
    # Real shape of a GIS_POINT result, as measured at Central: `type` is
    # "unknown" on every one and the id is always a composite `coord:` blob.
    # What the thing is lives in GIS_DRAW_CLASS, and a stop's real ID in
    # `description` — which on an EntryExit is the exit number instead.
    location = make_location(
        name=name, loc_id=f"coord:4889177:3757168:GDAV: {name}", match_quality=0
    )
    location.type = LocationType.UNKNOWN
    location.is_best = False
    location.distance = distance
    location.properties = {
        "distance": distance,
        "GIS_DRAW_CLASS_TYPE": "POINT",
        "GIS_DRAW_CLASS": draw_class,
        "GIS_NIVEAU": "1.0",
    }
    if description:
        location.properties["description"] = description
    return location


SYD = timezone(timedelta(hours=10))


def at(hour, minute):
    return datetime(2026, 9, 8, hour, minute, tzinfo=SYD)


# Real property keys from a live Pyrmont -> Engadine response. `accessArray`
# carries lift equipment heights and weight limits; the rest are internal GIS
# bookkeeping. None of it is readable by a model, and it was 28% of the payload.
REAL_STOP_JUNK = {
    "accessArray": [{"stoppointAccess": {"height": 780, "equipment": 0, "maxWeight": 0}}],
    "WheelchairAccess": "true",
    "AREA_NIVEAU_DIVA": "0",
    "areaGid": "G200932",
    "area": "0",
    "pbyb": "1",
}


# The three keys the platform is repeated under, verbatim from the same response.
PLATFORM_KEYS = ("stoppingPointPlanned", "plannedPlatformName", "platformName")


def make_stop(
    name="Sydney, Central Station, Platform 25",
    disassembled="Central Station, Platform 25",
    stop_id="200060",
    dep=None,
    dep_est=None,
    arr=None,
    arr_est=None,
    platform="Platform 25",
):
    # Mirrors the real nesting, which measurement confirmed on all 44 stops of a
    # live response: `name` strictly contains `disassembled_name`, which in turn
    # already contains the platform. Hence three widths of the same string.
    properties = dict(REAL_STOP_JUNK)
    if platform:
        properties.update(dict.fromkeys(PLATFORM_KEYS, platform))
    return Stop(
        id=stop_id,
        name=name,
        disassembled_name=disassembled,
        coord=Coordinate(-33.8832, 151.2069),
        departure_planned=dep,
        departure_estimated=dep_est,
        arrival_planned=arr,
        arrival_estimated=arr_est,
        wheelchair_access=True,
        properties=properties,
    )


def make_transport(mode=TransportMode.TRAIN, number="South Coast Line", towards="Waterfall"):
    empty = mode in (TransportMode.WALK, TransportMode.WALK_ALT)
    return Transport(
        id="" if empty else "T1",
        name="" if empty else "Sydney Trains Network",
        disassembled_name="",
        number="" if empty else number,
        icon_id=-1 if empty else 1,
        description="",
        product=None,
        destination_name="" if empty else towards,
        mode=mode,
    )


def make_leg(
    mode=TransportMode.TRAIN,
    duration=2370,
    origin=None,
    destination=None,
    coord_points=250,
    stops=30,
    infos=None,
):
    return Leg(
        duration=duration,
        origin=origin if origin is not None else make_stop(dep=at(18, 36), dep_est=at(18, 36)),
        destination=destination
        if destination is not None
        else make_stop(
            name="Engadine, Engadine Station, Platform 2",
            disassembled="Engadine Station, Platform 2",
            stop_id="221420",
            arr=at(19, 15),
            arr_est=at(19, 15),
            platform="Platform 2",
        ),
        transportation=make_transport(mode),
        stop_sequence=[
            make_stop(name=f"Suburb, Stop {i}", disassembled=f"S{i}", platform=None)
            for i in range(stops)
        ],
        coords=[Coordinate(-33.7 + i / 1000, 150.3 + i / 1000) for i in range(coord_points)],
        infos=infos or [],
        hints=[],
        properties={},
        is_realtime=True,
    )


def make_journey(legs=2):
    return Journey(legs=[make_leg() for _ in range(legs)])


def realistic_journey():
    """Walk -> Bus -> Train -> Walk: one interchange, two walking legs."""
    return Journey(
        legs=[
            make_leg(
                mode=TransportMode.WALK_ALT,
                duration=180,
                origin=make_stop(
                    "Pyrmont, 100 Harris St",
                    "100 Harris St",
                    "addr1",
                    dep=at(18, 8),
                    platform=None,
                ),
                destination=make_stop(
                    "Pyrmont, Miller St", "Miller St", "2009110", arr=at(18, 11), platform=None
                ),
            ),
            make_leg(
                mode=TransportMode.BUS,
                duration=390,
                origin=make_stop(
                    "Pyrmont, Miller St", "Miller St", "2009110", dep=at(18, 11), platform=None
                ),
                destination=make_stop(
                    "Ultimo, Broadway", "Broadway", "2007123", arr=at(18, 17), platform=None
                ),
            ),
            make_leg(
                mode=TransportMode.TRAIN,
                duration=2370,
                origin=make_stop(dep=at(18, 36), dep_est=at(18, 36)),
                destination=make_stop(
                    "Engadine, Engadine Station, Platform 2",
                    "Engadine Station, Platform 2",
                    "221420",
                    arr=at(19, 15),
                    platform="Platform 2",
                ),
            ),
            make_leg(
                mode=TransportMode.WALK_ALT,
                duration=60,
                origin=make_stop(
                    "Engadine, Geelong Rd", "Geelong Rd", "2233110", dep=at(19, 30), platform=None
                ),
                destination=make_stop(
                    "Engadine, 32 Geelong Rd",
                    "32 Geelong Rd",
                    "addr2",
                    arr=at(19, 31),
                    platform=None,
                ),
            ),
        ]
    )
