import math


MAX_RELEASE_SPEED = 0.04
MIN_SPIN_DURATION = 1800
MAX_SPIN_DURATION = 3500


def create_spin_plan(participant_count, target_index, gesture=None, *, variation=0.0, button_strength=0.55):
    if participant_count < 1 or not 0 <= target_index < participant_count:
        raise ValueError("The spin must target an eligible participant.")
    rotation = gesture["rotation"] % math.tau if gesture else 0.0
    velocity = gesture["velocity"] if gesture else MAX_RELEASE_SPEED * button_strength
    direction = -1 if velocity < 0 else 1
    strength = min(1.0, abs(velocity) / MAX_RELEASE_SPEED)
    desired_speed = 0.024 + strength * 0.04
    duration = max(
        MIN_SPIN_DURATION,
        min(MAX_SPIN_DURATION, MIN_SPIN_DURATION + strength * 1700 + variation * 400),
    )
    desired_rotation = -(target_index + 0.5) * math.tau / participant_count
    delta = ((desired_rotation - rotation) * direction) % math.tau
    # Cubic ease-out starts at 3 * distance / duration and slows smoothly to zero.
    turns = max(2, round((desired_speed * duration / 3 - delta) / math.tau))
    distance = turns * math.tau + delta
    return {
        "rotation": rotation,
        "end_rotation": rotation + direction * distance,
        "duration": duration,
    }
