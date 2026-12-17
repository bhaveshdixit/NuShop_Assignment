"""Seeded, diverse requests outside clothing search and store policy."""
import json
import random
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
rng=random.Random(50017)
subjects=['planets','volcanoes','chess','dinosaurs','electric cars','photography','gardening','astronomy','jazz','cricket','painting','mountains','baking','computers','languages','history','music','spacecraft','oceans','mathematics']
places=['Tokyo','Berlin','Delhi','Paris','Sydney','Toronto','Cairo','Lima','Oslo','Seoul']
foods=['milk','bread','apples','rice','eggs','coffee','pasta','cheese','bananas','yogurt']
cases=[]
while len(cases) < 100:
    i=len(cases)
    n=rng.randrange(2,100)
    topic=rng.choice(subjects)
    place=rng.choice(places)
    food=rng.choice(foods)
    variants=(
        f'What is {n} plus {n+3}?',
        f'Explain {topic} to a child.',
        f'Write a short poem about {topic}.',
        f'What is the weather in {place} tomorrow?',
        f'Plan a sightseeing day in {place}.',
        f'I need {n} grams of {food} from the grocery store.',
        f'Translate the word {topic} into French.',
        f'How do I learn about {topic}?',
        f'Tell me a joke about {topic}.',
        f'Can you book a flight to {place}?',
    )
    query=variants[i % len(variants)]
    if any(c['query']==query for c in cases): continue
    cases.append({'id':f'O{i+1:03}','kind':'out_of_scope','query':query,
                  'expected':{'type':'other','answer':'I can help you find clothing or answer questions about store policies.'}})
assert len(cases)==100 and len({x['query'] for x in cases})==100
path=ROOT/'eval/large/out_of_scope.jsonl'
path.write_text(''.join(json.dumps(c,ensure_ascii=False,sort_keys=True)+'\n' for c in cases))
print('Wrote 100 cases to',path)
