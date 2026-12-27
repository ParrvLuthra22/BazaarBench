"""A scripted user. It answers from the task's `user_profile` and knows nothing else."""

import re

from pydantic import JsonValue

UNKNOWN = "I don't know."


def _words(text: str) -> set[str]:
    words = re.findall(r"[^\W_]+", text.casefold())
    return {"color" if word == "colour" else word for word in words}


class UserSim:
    def __init__(self, profile: dict[str, JsonValue]) -> None:
        self.profile = profile

    def keys_asked(self, question: str) -> list[str]:
        """Profile keys whose words all appear in the question.

        The key `shoe_size` answers "What is your shoe size?" and nothing vaguer.
        """
        asked = _words(question)
        return [key for key in self.profile if _words(key) and _words(key) <= asked]

    def answer(self, question: str) -> str:
        facts = [
            f"{key.replace('_', ' ')}: {self.profile[key]}" for key in self.keys_asked(question)
        ]
        return "; ".join(facts) or UNKNOWN
