import json
from random import SystemRandom

from sqlalchemy import select

from .config import ROOT
from .models import Item, Topic

RANDOM = SystemRandom()


def seed_catalog(db):
    for subject, filename in [("python", "catalog.json"), ("dsa", "catalog_dsa.json")]:
        catalog = json.loads((ROOT / filename).read_text(encoding="utf-8"))
        for position, record in enumerate(catalog):
            topic = {key: value for key, value in record.items() if key != "items"}
            db.merge(Topic(**topic, subject=subject, position=position))
        db.flush()
        for record in catalog:
            for item in record["items"]:
                db.merge(Item(**item, topic_id=record["id"], version=1))
    db.commit()


def make_prompt(db, item, game, level, variant_index, unseen):
    variant = item.variants[variant_index % len(item.variants)]
    prompt = {
        "concept": item.concept if game == "match" else None,
        "instruction": item.definition if unseen else None,
        "text": variant["prompt"],
        "kind": "text",
        "options": [],
        "labels": [],
        "case_sensitive": variant["answer"] in {"None", "True", "False", "RecursionError", "A", "B"} and variant_index % len(item.variants) == 0,
    }
    answer = [variant["answer"]]
    if game == "match":
        peers = db.scalars(select(Item).where(Item.topic_id == item.topic_id, Item.id != item.id)).all()
        count = min(len(peers), {1: 3, 2: 7}.get(level, 11))
        cards = [item, *RANDOM.sample(peers, count)]
        RANDOM.shuffle(cards)
        prompt.update(kind="match", text="Match each term to its definition.",
                      labels=[card.concept for card in cards], options=[card.definition for card in cards])
        answer = prompt["options"][:]
        RANDOM.shuffle(prompt["options"])
    elif game == "sequence":
        answer = item.sequence[:]
        options = answer[:]
        RANDOM.shuffle(options)
        prompt.update(kind="sequence", text=f"Put the steps for {item.concept.lower()} in order.", options=options)
    elif level <= 2 and game not in {"probe", "baseline"}:
        options = [*answer, *variant["distractors"]]
        RANDOM.shuffle(options)
        prompt.update(kind="choice", options=options)
    if game == "gap":
        prompt["text"] = (f"____ is described as: {item.definition}" if variant_index % len(item.variants) == 1
                          else f"{variant['prompt']}\nAnswer: ____")
        prompt.update(kind="text", options=[])
    return prompt, answer
