# How Disaster Saviour works

One Python program does everything: it serves the pages, runs the AI and saves the data.
There is nothing else to install or start.

## What happens to one photo

```mermaid
graph TD
    A[Photo is uploaded] --> B{Is it a real photo?}
    B -->|No| X[Say what is wrong. Save nothing.]
    B -->|Yes| C{Do we know the place?}
    C -->|No GPS and no map click| X
    C -->|Yes| D[YOLO looks for people and damage]
    D -->|The AI failed| X
    D --> E{Is there a zone within 25 metres?}
    E -->|No| F[Make a new zone]
    E -->|Yes, waiting| G[Keep the higher people count and the worse damage]
    E -->|Yes, closed, and something is seen| H[Put it back on the list]
    F --> I[Save the photo and what the AI saw]
    G --> I
    H --> I
    I --> J[The Command page shows it within 4 seconds]
```

If a closed zone gets a new photo and nothing is seen in it, the photo is saved and the zone stays closed.

## Two doors

```mermaid
graph TD
    A[First page: who are you?] --> B[Coordinator]
    A --> C[Rescue team]
    B --> D[Name, own password, and a new pass key]
    D --> E[A new operation]
    C --> F[Enter the pass key]
    F --> G[Give the team name and how many people it can carry]
    G --> E
    E --> H[Coordinator: Command page]
    E --> I[Team: My job page]
```

Everything belongs to one operation: places, teams and the log. The server checks this on every request.

## How the decision is made

```mermaid
graph TD
    A[Waiting zones and their scores] --> C[plan.py]
    B[Teams: position, seats, free or busy] --> C
    C --> D[Most points first, nearest team that can take everyone]
    D --> E[The Command page suggests who, where and why]
    E --> F{The coordinator decides}
    F -->|Yes| G[The team sees its job]
    F -->|Another team| G
    F -->|The AI is wrong| X[Correct the numbers, or false alarm]
    X --> A
    G --> H[We saved them: how many? Is anyone still there?]
    H -->|Nobody is left| I[The zone is saved]
    H -->|Some are left| J[The zone stays on the list with that number]
    I --> K[The team brings people to a safe place, then presses We are ready]
    J --> K
    K --> C
```

The plan is worked out again each time the page asks, so a new photo or a free team changes it within 4 seconds.

Every change to a team or a zone goes through `changes()` in `rescue.py`. It lets only one change happen at a time, with fresh data.
If the plan changed after the coordinator looked at it, nobody is sent, and the coordinator gets a message.

## The rules for who goes where

The rules are in [`plan.py`](plan.py):

1. The place with the most points gets a team first.
2. The nearest free team goes there. A team that cannot carry everyone counts as 15 km farther away,
   so one big team can go instead of two small ones.
3. If a team cannot carry everyone, the place keeps points for the people who are left. It gets a second
   team only if it is still more urgent than the other places.
4. If no team is free and a Critical place has nobody, the app suggests moving a team from a place that is not Critical.

Tested on 1,000 made-up disasters with 6 to 12 places and only 2 to 5 teams (`python simulate.py`):

| | People with a seat | Critical places with a team |
| :--- | ---: | ---: |
| First reported, first helped | 28% | 40% |
| This plan | **46%** | **65%** |

These disasters are random numbers, so this shows that the rules work, not how many lives they save.

**What the plan does not know:** roads, blocked bridges, traffic, or what a team can do (a boat or an ambulance).
Distances are straight lines, and each team is counted for one trip.

## How good is the AI?

Tested on the 300 photos in `test_dataset.zip`, 75 of each type. Run it yourself with `python -m ml.evaluate`.

| Photos of | Critical | High | Medium | Low |
| :--- | ---: | ---: | ---: | ---: |
| Earthquake | 12 | 5 | 43 | 15 |
| Fire | 1 | 3 | 63 | 8 |
| Flood | 3 | 7 | 52 | 13 |
| Normal (no disaster) | 1 | 3 | 42 | 29 |

- **Missed:** 36 of 225 disaster photos are marked Low, because the AI saw nothing in them.
- **False alarms:** 46 of 75 normal photos are marked Medium or higher. This is the biggest weakness.
  The models need more training with normal photos.
- **Not measured:** how well it counts people. The test photos have no people counts.

Results saved in the model files from training:

| Model | Started from | Precision | Recall |
| :--- | :--- | ---: | ---: |
| People | YOLOv8 nano, 100 epochs | 85% | 74% |
| Damage | YOLOv8 small, 60 epochs | 85% | 80% |

## Words used in the code

- **Zone:** one place. It has a position, a people count, a damage level, a status, and how many people were saved there.
- **Report:** one photo of a zone and everything the AI saw in it. Reports are never changed.
- **Operation:** one rescue. It has one pass key, one coordinator, their teams and their zones.
- **Team:** a rescue team. It has a position, a number of seats, and the zone it was sent to. No zone means it has no job.
- **Status:** `pending` (waiting), `rescued` or `false_alarm`. A coordinator or the team at that place changes it, with one exception:
  a new photo can put a closed zone back on the list.

## Choices, and why

| Choice | Why |
| :--- | :--- |
| A simple points rule, not XGBoost | There was no real data to train on. XGBoost had only copied a made-up formula. A rule can be explained to a rescue team. |
| Scores and plans are worked out when needed, not saved | A saved score or plan can be out of date. |
| The coordinator has a password, and not only the pass key | All teams know the pass key. With only a pass key, every team could become the coordinator. |
| A team has no account | In an emergency nobody wants to make a password. The pass key and a name are enough. |
| Operations cannot see each other | Then anybody may start one, and a stranger cannot send your teams to the wrong place. |
| The number from the team replaces the number from the photo | The team is there and can see. The AI only guesses. |
| There is no automatic mode | The AI marks many safe places as Medium, and it does not know roads or bridges. A person must be responsible for sending people into danger. |
| The coordinator can correct the AI, up or down | A person who looks at the photo knows better. The log keeps the old and the new numbers. |
| The log says when a choice was not the suggestion | Later you can see where the app and the person disagreed, and make the rules better. |
| "Send all" sends everybody or nobody | If something changed a moment ago, the coordinator must see the new plan first. |
| A team never leaves a Critical place | People there would lose their help in the middle of a rescue. |
| The plan takes one place at a time, most urgent first | It is not always the best possible plan, but a rescue leader can follow every step. |
| The AI can raise the danger but not lower it | It misses about 1 in 4 people. "Nobody seen" does not mean nobody is there. |
| If the AI fails, the photo is refused | "0 people" and "could not check" must never look the same. |
| One photo at a time through the AI | YOLO models are not safe to share between threads. Other pages keep working while a photo waits. |
| Photos are kept | A person must be able to check the AI. Photos marked as false alarms can also help to train a better model. |
| SQLite | One file, no setup, works without internet. It is right for one team on one server. |
| The page asks for news every 4 seconds | Much simpler than a live connection, and fast enough for this job. |

## Limits

- **One server only.** The password-guessing limit and the AI lock are kept in memory, so use one worker.
- **Big photos lose detail.** YOLO shrinks every photo to 640 pixels, so people who look very small can be missed.
- **Anyone with the pass key can join as a team.** The coordinator sees every team, can remove one, and can change the key.
- **Phones must reach the coordinator's computer.** The range of a Wi-Fi or hotspot is short. Far away, a phone needs mobile internet and the app on a server.
- **Without https, others on the same Wi-Fi could read the pass key.** Use a Wi-Fi with a password, or put the app behind https.

## What is in each file

```text
main.py            The pages, and checking a photo
auth.py            The two doors: coordinator with a password, team with the pass key
command.py         What a coordinator can do
teams.py           What a rescue team can do
rescue.py          What happens when a team is sent, a place is closed or people are saved
plan.py            The rules for who goes where
zones.py           Which photos belong to one place, and what a new photo changes
simulate.py        Tests the plan on 1,000 made-up disasters
settings.py        Secrets and folders
database.py        Opens the SQLite database
models_db.py       Database tables
ml/scoring.py      The points rule
ml/inference.py    Runs the two YOLO models
ml/photo.py        Opens photos and reads their GPS
ml/evaluate.py     Tests the AI on 300 photos
models/            The trained models
templates/         HTML pages
static/            CSS, JavaScript, and Leaflet for the map
tests/             Automatic tests
```
