# Adding a new fault class

The model can learn any fault name you give it. You do not need to change code.

1. **Log real readings for that fault.** In `esp32_pv_client.ino` set `LABEL = "Bypass Diode Failure"` (your fault's name, same spelling every time), create the fault safely on the panel, upload, and let it run until you have at least 100 readings (more is better). Set `LABEL = ""` again afterwards.
2. **Export** the Supabase `readings` table as CSV (Table Editor > Export). Rows with a `label` are your training data. Delete rows of `fake-esp32` first.
3. **Retrain** on your computer, in the project folder with `venv` active:
   `python train_model.py --own readings.csv`
   It prints how many rows each class has and warns if a class is too small. It writes new `model.joblib` and `severity_model.joblib`.
4. **Optional advice text.** Create `actions.json` next to `main.py`:
   `{"Bypass Diode Failure": "Check the bypass diode and the junction box."}`
   Without it the dashboard shows a generic "Inspect the panel..." message.
5. **Deploy:** `git add .` then `git commit -m "New fault class"` then `git push`. Render redeploys and the dashboard picks up the new class by itself (it reads `/api/faults`).

Notes
- Keep the old classes in your CSV: `train_model.py` always mixes your rows with the public dataset, so existing faults are not forgotten.
- A class with fewer than about 30 rows will be unreliable; with fewer than 2 it is dropped.
- Faults that look alike in V, I, light and temperature (dust, degradation, hotspot) will always be confused. Only add faults that change the readings in a distinctive way.
