"""Утилиты игр."""
import random


def pick_roulette_user(members):
    """Choose uniformly from current group members; past spins do not affect odds."""
    return random.choice([member.user for member in members])
