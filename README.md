# Disaster Saviour

When a flood or a landslide hits, there are always more people waiting than teams to save them.
Someone has to decide who gets help first, in minutes, with people's lives on the line.
Nobody thinks clearly under that kind of pressure.

We built Disaster Saviour to help that person. It looks at drone photos, finds people and damage,
and suggests which rescue team should go where first. It also tells you why.
**The final decision is always made by a human.**

![The Command page: the suggestion on the left, the map with places and teams on the right](docs/command-page.jpg)

*An example with made-up places and teams.*

## How it works

1. The **coordinator** starts a rescue and gets a pass key for the teams.
2. Each **rescue team** enters the pass key on its phone and types its name.
3. Someone adds drone photos. The AI looks for people, fire, floods, landslides and damaged buildings.
4. Every place gets a score from 0 to 100, from Low to Critical.
5. The app suggests: "Send Boat 2 to zone 1?" The coordinator decides.
6. The team saves the people, presses **We saved them**, and is ready for the next job.

## Why a human decides

The AI makes mistakes. It also doesn't know that a bridge is broken or that a team is tired.
So the app never sends anyone by itself. The coordinator can say yes, choose another team,
correct what the AI saw, or mark a false alarm. The app keeps a record of who decided what.

## Try it yourself

You need Python 3.12.

```bash
git clone https://github.com/hharsh24/disaster-saviour.git
cd disaster-saviour
pip install -r requirements.txt
python main.py
```

1. Open http://localhost:8000 and choose **Coordinator**.
2. Add a few photos. If you have none, use some from `test_dataset.zip`.
3. Open a private window, choose **Rescue team**, and enter your pass key.
4. Go back to the Command page and make your first decision.

To let phones on the same Wi-Fi join, start it with `python main.py --share`.
Use a Wi-Fi with a password, because everyone on it can open the first page.

## How a place gets its score

We wanted a rule that anyone can check by hand, so there is no hidden maths.

| What the AI sees | Points |
| :--- | :--- |
| 1 person | 30 |
| 2 people | 40 |
| 10 people | 54.5 |
| Fire, flood or damaged building | + 25 |
| Landslide | + 40 |

70 or more is **Critical**, 50 is **High**, 25 is **Medium**, and the rest is **Low**.
More people always means more points, but never more than 60.

## No internet? It still works

After a disaster the network is often down. The AI, the scores, the suggestions and the teams all work
without internet. The phones only need the Wi-Fi or hotspot of the coordinator's computer.

Only the street map, the place search and the Google Maps button need internet. Without it, the map shows
a simple grid with your places and teams.

## How good is it?

We would rather be honest than impressive.

- We tested the AI on 300 photos. It missed 36 of 225 disaster photos.
- It gave a false alarm on 46 of 75 normal photos. This is its biggest weakness.
- In 1,000 made-up disasters, our plan found a seat for 46% of the people. Helping in the order of the reports
  found one for 28%. The disasters are random numbers, so this tests our rules, not real life.

**This is a prototype. It does not contact any rescue service. For an emergency in India, call 112.**

## What we want to do next

- Train the AI with more normal photos, so it raises fewer false alarms.
- Measure how well it counts people.
- Teach the plan about roads, and about the difference between a boat and an ambulance.
- Try it with real phones, outside.

## Want to know more?

- [ARCHITECTURE.md](ARCHITECTURE.md): how it works inside, all test results, and what each file does
- [CHANGES.md](CHANGES.md): what we changed, why, and where our ideas came from

To run the 140 tests: `pip install -r requirements-dev.txt`, then `python -m pytest`.

## Team

This started as a hackathon project by
[hharsh24](https://github.com/hharsh24),
[Satyam Gupta](https://github.com/isatyam18) and
[Somehowlostwithin](https://github.com/Somehowlostwithin).

## License

Our code is under the [MIT License](LICENSE). The AI uses [Ultralytics YOLO](https://github.com/ultralytics/ultralytics),
which has its own license (AGPL-3.0). Please read it before you use this in a paid or closed product.
