"""Shared test fixtures.

``ccsds_payload`` mirrors what CDM providers actually send: uppercase CCSDS
keys, numbers encoded as strings, and a vendor extension the schema does not
model. Tests in other apps import it from here rather than redefining it.
"""

from datetime import timedelta

from django.utils import timezone


def ccsds_payload(**overrides) -> dict:
    """A CCSDS-style payload with uppercase keys and string-encoded numbers.

    Both are what providers actually send, and both are what the serializer has
    to accept without special-casing at the call site.
    """
    tca = timezone.now() + timedelta(days=2)
    payload = {
        "CCSDS_CDM_VERS": "1.0",
        "CREATION_DATE": timezone.now().isoformat(),
        "ORIGINATOR": "CSSI/18SDS",
        "MESSAGE_ID": "CDM-TEST-0001",
        "TCA": tca.isoformat(),
        "MISS_DISTANCE": "412.5",
        "COLLISION_PROBABILITY": "1.2e-5",
        "SAT1_OBJECT": "OBJECT1",
        "SAT1_OBJECT_DESIGNATOR": "32382",
        "SAT1_OBJECT_NAME": "RADARSAT-2",
        "SAT1_OBJECT_TYPE": "PAYLOAD",
        "SAT1_MANEUVERABLE": "YES",
        "SAT1_X": "7000.0",
        "SAT1_Y": "0.0",
        "SAT1_Z": "0.0",
        "SAT1_X_DOT": "0.0",
        "SAT1_Y_DOT": "7.546",
        "SAT1_Z_DOT": "0.0",
        "SAT1_CR_R": "2500.0",
        "SAT1_CT_R": "-1200.0",
        "SAT1_CT_T": "40000.0",
        "SAT1_CN_R": "0.0",
        "SAT1_CN_T": "0.0",
        "SAT1_CN_N": "3600.0",
        "SAT2_OBJECT": "OBJECT2",
        "SAT2_OBJECT_DESIGNATOR": "34567",
        "SAT2_OBJECT_NAME": "COSMOS 2251 DEB",
        "SAT2_OBJECT_TYPE": "DEBRIS",
        "SAT2_MANEUVERABLE": "NO",
        "SAT2_X": "7000.0",
        "SAT2_Y": "0.0",
        "SAT2_Z": "0.4125",
        "SAT2_X_DOT": "0.0",
        "SAT2_Y_DOT": "0.0",
        "SAT2_Z_DOT": "7.546",
        "SAT2_CR_R": "10000.0",
        "SAT2_CT_R": "-5000.0",
        "SAT2_CT_T": "250000.0",
        "SAT2_CN_R": "0.0",
        "SAT2_CN_T": "0.0",
        "SAT2_CN_N": "14400.0",
        # A vendor extension we don't model: it must survive, not be dropped.
        "COMMENT_SCREENING_OPTION": "COVARIANCE",
    }
    payload.update(overrides)
    return payload
