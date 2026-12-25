"""PDPA consent versions and the adult-only rule for AI food processing."""

from datetime import date

# v1.1 is the first text that names the external AI recipient, so older consents
# never authorize sending data out. Add a new version when the recipient changes.
CURRENT_CONSENT_VERSION = "PDPA-v1.1"
AI_CONSENT_VERSIONS = frozenset({CURRENT_CONSENT_VERSION})

MINIMUM_ATHLETE_AGE = 18


def is_adult(date_of_birth: date, today: date) -> bool:
    age = today.year - date_of_birth.year
    if (today.month, today.day) < (date_of_birth.month, date_of_birth.day):
        age -= 1
    return age >= MINIMUM_ATHLETE_AGE
