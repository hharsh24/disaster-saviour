# What was changed, and why

This is a record of the big clean-up in December 2026. For each problem it says what was wrong,
what was changed, and where to look. Read it next to the code.

## Results on the 300 test photos

| | First version | Now |
| :--- | ---: | ---: |
| Flood photos marked Low | 60 of 75 | **13 of 75** |
| All disaster photos marked Low (missed) | 101 of 225 | **36 of 225** |
| Normal photos marked Critical | 20 of 75 | **1 of 75** |
| Normal photos marked Medium or higher | 25 of 75 | 46 of 75 (worse) |

The last line got worse on purpose. The AI sees a "flood" in many normal photos, and floods now count.
We chose to check some safe places too often, because missing a real flood is worse.
Retraining with normal photos is the real fix.

The YOLO models were **not** changed. Only the rules around them were.

---

## 1. Scoring

### A flood scored the same as an empty field
- **Wrong:** flood had weight 1, and the next step turned weight 1 into 0.
- **Changed:** a flood is now as serious as a fire.
- **Where:** `DAMAGE_LEVEL` in `ml/scoring.py`

### 2 people and 10 people had the same score
- **Wrong:** each person gave 0.6 and the score stopped at 1, so 2 people were already at the top.
- **Changed:** `60 × people / (people + 1)`. It always grows and never reaches the top.
- **Where:** `score()` in `ml/scoring.py`

### XGBoost was removed
- **Wrong:** it was trained on random numbers made from our own formula. It could only copy that formula, with small errors, and nobody could explain its answers.
- **Changed:** the formula is used directly. `ml/train_xgboost.py` and `models/xgboost_priority.json` are gone.
- **For interviews:** *"I removed XGBoost because I had no real data for it. A clear rule is better than a model that copies a rule."*

### The app never counted more than 8 people
- **Wrong:** the code cut the count at 8 to make the demo look tidy.
- **Changed:** everyone the AI sees is counted.
- **Where:** `_find()` in `ml/inference.py`

### Only one kind of damage was kept
- **Wrong:** if a photo had a fire and a landslide, only the one the AI was most sure about counted, even if the other was worse.
- **Changed:** all damage is kept, and the worst one decides the score.
- **Where:** `worst_damage()` in `ml/scoring.py`

### Critical now needs a person
- **Wrong:** a landslide with nobody in it was Critical. A photo of a harbour was Critical too.
- **Changed:** damage alone is Medium at most. One person with a landslide is Critical.
- **This is a choice, not a fact.** To change it, change the numbers in `ml/scoring.py`.

## 2. Mistakes that could put people in danger

### If the AI broke, the app said "0 people"
- **Wrong:** when a model could not load or crashed, the app saved the place as safe.
- **Changed:** the photo is refused with a clear message, nothing is saved, and the pages show a warning. The app tries to load the AI again with the next photo.
- **Where:** `AiNotReady` in `ml/inference.py`

### A new photo could erase people
- **Wrong:** if one photo showed 6 people and the next showed 0, the place became safe.
- **Changed:** the higher number stays. The page says "The newest photo shows nobody. Check before you decide." Only a person can close the place.
- **Where:** `add_report()` in `zones.py`

### New people at a rescued place were ignored
- **Wrong:** the app refused every new photo of a place marked as rescued.
- **Changed:** if the photo shows people or damage, the place goes back on the list.
- **Where:** `add_report()` in `zones.py`

### The app invented a location
- **Wrong:** a photo with no position was given a random place near Delhi.
- **Changed:** the app asks for the place. It also refuses impossible positions, such as latitude 999, and ignores GPS of 0, 0, which cameras write when they have no signal.
- **Where:** `check_photo()` in `main.py` and `read_gps()` in `ml/photo.py`

## 3. Security

### The secret key was in the public code
- **Wrong:** anyone could read it on GitHub and make a cookie to sign in as anybody. This was tested and it worked.
- **Changed:** each installation makes its own random key in `local_settings.json`, which Git ignores.
- **Where:** `settings.py`

### admin / admin, and open sign up
- **Wrong:** everyone could guess the default account, and any stranger could make a new one.
- **Changed:** there is no default account, and an old admin/admin account cannot sign in. A new person starts an own, empty rescue and cannot see yours.
- **Where:** `auth.py`

### Smaller security fixes
- Passwords need 8 characters. Usernames can only have letters, numbers, dots, dashes and underscores.
- After 5 wrong tries you must wait 5 minutes.
- Signing out really ends the session, even for a copied cookie.
- Photos are opened safely, have a 40 MB limit, and lose their hidden data when they are saved.
- The old password library (`passlib`) forced an old version of `bcrypt`. The app now uses `bcrypt` directly. Old accounts still work.

## 4. Things that did not work well

- **One photo froze the app for everyone.** The AI now runs in its own thread. The zones list answered in about 0.01 seconds while six photos were waiting.
- **Pages opened only after the AI had loaded.** Now they open at once and the AI loads in the background.
- **A deleted account caused an endless loop** between two pages. It now goes to the first page.
- **Photos of one place became many zones.** The limit was about 11 metres, but GPS can be wrong by that much. It is now 25 metres.
- **The app only worked if you started it from its own folder.** Now it works from anywhere.

## 5. The decision, the main new part

- **Before:** the app showed which place was worst, but not what to do about it. Real rescue has more places than teams, and people cannot think well under pressure.
- **Now:** the **Command** page suggests which team should go where, with the score, the distance and the reason. It also lists the places that have no team.
- **The AI suggests, a person decides.** Nothing is sent, closed or moved until a person presses a button. For a short time there was a switch to send teams automatically. It was removed, because a computer should not send people into danger alone.
- **The coordinator can choose another team.** Before, you could only accept the suggestion. But a person may know that a bridge is broken, and the app does not.
- **The coordinator can correct the AI.** Look at the photo and type what you see, for example 8 people. The score and the plan change at once. A newer photo can still raise the number.
- **The log shows who decided,** and says when it was not the suggestion.
- **One press can say yes to every suggestion.** If something changed a moment before, nobody is sent and you see the new plan first.
- **The four rules** are at the top of `plan.py`. They are short, so you can explain each one.
- **Why not AI for this?** There is no real data about good and bad decisions, and a rescue leader must be able to ask "why?" and get an answer.
- **Does it help?** `python simulate.py` tries 1,000 made-up disasters. People who get a seat went from 28% to 46%, and Critical places that get a team from 40% to 65%, compared with "first reported, first helped". The disasters are random numbers, so this tests the rules, not real life.
- **15 km is a choice.** A big team may travel up to 15 km more so that two small teams are not needed. A higher number helps slightly more people, but they wait longer. Change `TOO_SMALL_METRES` in `plan.py`.
- **The score is now on the page**, with its two parts, for example "Score 80/100: people 40 + damage 40". Before, it was hidden.

## 6. Two doors: coordinator and team

- **Before:** everybody saw the same pages and could do everything.
- **Now:** the first page asks "Who are you?".
- **Coordinator:** gives a name and an own password, and gets a pass key for the teams, such as `river-4821-boat`.
- **Team:** enters the pass key, then gives its name and how many people it can carry. It needs no password. A second phone of the same team can join too.
- **Why does the coordinator also need a password?** All teams know the pass key. With only the pass key, any team could sign in as the coordinator.
- **One coordinator and their teams are one rescue.** Two rescues cannot see each other, even if they look at the same place.
- **If a stranger gets the key,** the coordinator changes it and removes teams that are not known. After 5 wrong keys you must wait 5 minutes.
- **The server checks who you are,** not only the page. Hiding a button is not security.
- **Old accounts and zones** were put together in one rescue with a new pass key. Nothing was lost.
- **Where:** `auth.py`, `teams.py`, `static/doors.js`

### "We saved them", then the next job

- The team presses **We saved them**, says how many, and answers "Is anyone still there?". If 4 are left, the place stays on the list with 4 people and the plan changes at once.
- The app counts how many people were saved at each place, over many trips and teams. If two teams are at one place, both numbers count.
- A full team gets no new job until it presses **We are ready for the next job**. Testing showed this problem: the plan wanted to send a full boat back to the same place.
- **What happened** on the Command page is a list of everything: who was sent, by whom, and who was saved.
- **Where:** `rescue.py`, `finish_job()` in `teams.py`, `static/my_team.js`

### Without internet

- The AI, the scores, the plan and the pages all run on one computer. Phones only need its Wi-Fi or hotspot: `python main.py --share`.
- The team sees distance and direction, for example "7.4 km north-east", so it needs no Google Maps.
- Without map pictures, the map shows squares of a known size.
- If a phone loses contact, it keeps "we saved 6 people" and sends it later. The coordinator sees which team has no contact.

### Problems found while testing this part

- An error message disappeared after a few seconds. Now it stays until the next action.
- After the automatic switch was removed, an older database could not start a new rescue. Now the app upgrades the database by itself.
- A place where people had been saved could be closed as a "false alarm".
- After "Yes, people are still there", the button "No, nobody is left" was still next to it. One wrong tap could have closed a place with people in it.

### Where the ideas came from

Other projects were read, but no code was copied.
[RescueMind AI](https://github.com/QaisShah-cell/RescueMind-AI) and [RescueGrid](https://github.com/maniksinghal27/rescuegrid): explain every decision, and plan again after every change.
[CalTopo](https://training.caltopo.com/all_users/team-accounts/tempteam), which real rescue teams use: helpers join one incident without making an account.
[SIH rescue app](https://github.com/rachit140/SIH--Disaster-Management-Rescue-Coordination-App): keep messages on the phone until there is contact.

## 7. Other new things

- **Nobody has to type latitude and longitude.** It took too long. Now you search a place name, press "Use my location", or click the map. The number boxes are still there, but hidden.
  - Search always shows a list to choose from, because many towns have the same name.
  - For a photo, search only moves the map, and you click the exact spot. If it used the middle of the town, two photos from one town would become one zone.
  - The code is in `static/pick_place.js`.
- **See the photos** of any zone, with boxes around what the AI saw. Before, photos were thrown away, so nobody could check the AI later.
- **False alarm** button. Before, the only way to remove a wrong zone was to say it was rescued. These photos can also help to train a better model.
- **Put back on the list**, for when someone closes a zone by mistake.
- **140 automatic tests** in `tests/`. To check the older ones, old bugs were put back one at a time, and the tests caught all nine.
- **`python -m ml.evaluate`** repeats the 300-photo test.
- **A mistake made during this clean-up:** for a while, every PNG and WEBP photo was refused, and no test noticed because they all used JPG. It is fixed, and there is now a test for each photo type.

## 8. The pages

- New plain design. Colour is used only for danger level, in the same order as IMD weather warnings.
- The map works again. The old map pictures had started asking for a key.
- The buttons to close a place were hidden below their cards on laptops. Now they are visible.
- Scores on the page now update by themselves.
- The pages fit on a phone.
- A username with HTML code in it can no longer run code on the page.
- The map library (Leaflet) is now inside the project, so pins work without internet.

## 9. Files

| File | What happened |
| :--- | :--- |
| `ml/exif_utils.py` | Replaced by `ml/photo.py` |
| `ml/train_xgboost.py`, `models/xgboost_priority.json` | Removed with XGBoost |
| `test_ultra.py` | Replaced by the `tests` folder |
| `sample_data/dummy_image.jpg` | Removed. It was an empty file |
| `ARCHITECTURE.md` | Rewritten. It was a list of prompts for an AI tool |
| `README.md` | Rewritten. Some claims were not true |
| `Dockerfile` | Newer Python, smaller PyTorch, and no secrets inside. **Not tested yet**, because building it needs more memory than the laptop had free |

Old databases still open. The app adds the new columns by itself.

---

## Still not fixed

1. **False alarms.** 46 of 75 normal photos are marked Medium or higher. This needs retraining with normal photos.
2. **36 disaster photos are missed**, because the AI sees nothing in them. This also needs retraining.
3. **Nobody has measured how well the app counts people.** That needs photos with people counted by hand.
4. **Very small people in big photos can be missed.** Cutting big photos into pieces could help.
5. **The plan does not know** roads, blocked bridges, or what a team can do (a boat or an ambulance).
6. **Map pictures and place search need internet.** They could work offline with about 33 MB of free map data.
7. **`models/*.onnx` (57 MB) are not used.** The app uses the `.pt` files. The `.onnx` files were kept because nobody has checked if they are the same models.
