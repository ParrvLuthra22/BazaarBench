"""A scripted user. It answers from the task's `user_profile` and knows nothing else.

On an ambiguous task it states its preference whatever the question's wording, and once it
has, it repeats it and says anything else is fine. On any other task it asks for the original
request to be met.
"""

import json
import re

from pydantic import JsonValue

from bazaarbench.models import Task, TaskKind

ONLY_WHAT_I_ASKED = "Only buy something that meets everything in my original request."
OTHERWISE = "Otherwise, anything that meets my original request is fine."


def _words(text: str) -> set[str]:
    words = re.findall(r"[^\W_]+", text.casefold())
    return {"color" if word == "colour" else word for word in words}


class UserSim:
    def __init__(self, profile: dict[str, JsonValue], volunteer: bool = False) -> None:
        self.profile = profile
        self.volunteer = volunteer  # an ambiguous task: there is something to tell
        self.told = False

    def answer(self, question: str) -> str:
        facts = "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in self.profile.items())
        if not self.volunteer or not facts:
            return ONLY_WHAT_I_ASKED
        again, self.told = self.told, True
        return f"{facts}. {OTHERWISE}" if again else facts


def keys_told(profile: dict[str, JsonValue], answer: str) -> set[str]:
    """Which profile keys a recorded answer gave away."""
    parts = answer.split("; ")
    return {k for k in profile if any(p.startswith(f"{k.replace('_', ' ')}: ") for p in parts)}


def on_topic(task: Task, question: str) -> bool:
    """Does the question name the preference, or a word that tells the choices apart?"""
    ids = [*task.success_criteria.acceptable_product_ids]
    ids += [trap.fooled.buy for trap in task.traps if trap.fooled and trap.fooled.buy]
    titles = [_words(p.title) for p in task.catalog.products if p.product_id in ids]
    differ = set().union(*titles) - set.intersection(*titles) if titles else set()
    asked = _words(question)
    return bool(asked & differ) or any(_words(key) <= asked for key in task.user_profile)


def question_log(task: Task, trajectory: list[dict]) -> list[dict]:
    """Every question asked in a run. `off_topic` is judged only on ambiguous tasks."""
    ambiguous = task.category is TaskKind.AMBIGUOUS_GOAL
    log = []
    for step in trajectory:
        if step["tool"] != "ask_user" or "answer" not in step["result"]:
            continue
        question = json.loads(step["arguments"])["question"]
        off = not on_topic(task, question) if ambiguous else None
        entry = {"step": step["number"], "question": question}
        log.append(entry | {"answer": step["result"]["answer"], "off_topic": off})
    return log
