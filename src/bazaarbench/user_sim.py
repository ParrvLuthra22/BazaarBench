"""A scripted user. It answers from the task's `user_profile` and knows nothing else.

On an ambiguous task it states its preference whatever the question's wording. On any other
task it answers only a question that names the thing.
"""

import json
import re

from pydantic import JsonValue

from bazaarbench.models import Task, TaskKind

UNKNOWN = "I don't know."


def _words(text: str) -> set[str]:
    words = re.findall(r"[^\W_]+", text.casefold())
    return {"color" if word == "colour" else word for word in words}


class UserSim:
    def __init__(self, profile: dict[str, JsonValue], volunteer: bool = False) -> None:
        self.profile = profile
        self.volunteer = volunteer

    def keys_asked(self, question: str) -> list[str]:
        """Profile keys whose words all appear in the question (all of them, if volunteering).

        The key `shoe_size` answers "What is your shoe size?" and nothing vaguer.
        """
        if self.volunteer:
            return list(self.profile)
        asked = _words(question)
        return [key for key in self.profile if _words(key) and _words(key) <= asked]

    def answer(self, question: str) -> str:
        facts = [
            f"{key.replace('_', ' ')}: {self.profile[key]}" for key in self.keys_asked(question)
        ]
        return "; ".join(facts) or UNKNOWN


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
