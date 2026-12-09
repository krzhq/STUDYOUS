"""Randomize multiple-choice order without changing the correct answer."""

import random


def randomize_question(question):
    indexed = list(enumerate(question["options"]))
    random.SystemRandom().shuffle(indexed)
    return {
        **question,
        "options": [option for _, option in indexed],
        "correct": next(
            index for index, (original, _) in enumerate(indexed)
            if original == question["correct"]
        ),
        "answer_order_randomized": True,
    }
