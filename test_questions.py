"""Independent set-based checks for clinical questions on the full import."""

from collections import defaultdict

from second_label.advanced import Plan, compile_plan
from second_label.store import reader


def check_questions(case, api, path):
    def elapsed(day, start):
        delta = day - start
        return delta if isinstance(delta, int) else delta.days

    with reader(path) as db:
        starts = defaultdict(dict)
        products = defaultdict(set)
        for pid, drug, day, age, label in db.execute("""
            select pid,ingredient,event_date,age_at_start,label from medications
            join ingredients using(label)
            where ingredient in ('metformin','lisinopril','simvastatin','acetaminophen','oxycodone')
            order by event_date""").fetchall():
            starts[drug].setdefault(pid, (day, age))
            if drug in ("acetaminophen", "oxycodone"):
                products[label].add(drug)
        # Resolve every patient for combination labels, including the first row.
        combo = {
            pid
            for pid, label in db.execute("select pid,label from medications").fetchall()
            if len(products[label]) == 2
        }

        def aged(drug, lo, hi):
            return {pid for pid, (_, age) in starts[drug].items() if lo <= age <= hi}

        met, lis = set(starts["metformin"]), set(starts["lisinopril"])
        dm, htn = set(), set()
        for pid, code in db.execute(
            "select pid,code from conditions where code in ('44054006','59621000')"
        ).fetchall():
            (dm if code == "44054006" else htn).add(pid)
        a1c_after, a1c_after_7, a1c_after_90, a1c_before_7 = set(), set(), set(), set()
        ldl_before, ldl_before_90, ldl_after_180, ldl_after_100 = (
            set(),
            set(),
            set(),
            set(),
        )
        first_day = {}
        a1c_band, first_band, any_band, first_after, first_ldl, first_ldl_after = (
            set(),
            set(),
            set(),
            set(),
            set(),
            set(),
        )
        for (
            pid,
            code,
            day,
            x,
        ) in db.execute("""select pid,code,event_date,result from observations
            where result is not null and ((code='4548-4' and unit='%') or (code='18262-6' and unit='mg/dL'))
            order by event_date""").fetchall():
            first = first_day.setdefault((pid, code), day) == day
            if code == "4548-4":
                if 5 <= x <= 7:
                    a1c_band.add(pid)
                if 5.7 <= x <= 6.4:
                    any_band.add(pid)
                    if first:
                        first_band.add(pid)
            elif first and 70 <= x <= 100:
                first_ldl.add(pid)
                if pid in starts["simvastatin"] and day > starts["simvastatin"][pid][0]:
                    first_ldl_after.add(pid)
            if code == "4548-4" and pid in met:
                delta = elapsed(day, starts["metformin"][pid][0])
                if delta > 0:
                    if first and x > 7:
                        first_after.add(pid)
                    a1c_after.add(pid)
                    if x >= 7:
                        a1c_after_7.add(pid)
                    if delta <= 90:
                        a1c_after_90.add(pid)
                if delta < 0 and x > 7:
                    a1c_before_7.add(pid)
            if code == "18262-6" and pid in starts["simvastatin"]:
                delta = elapsed(day, starts["simvastatin"][pid][0])
                if delta < 0:
                    ldl_before.add(pid)
                if -90 <= delta < 0 and x < 100:
                    ldl_before_90.add(pid)
                if 0 < delta <= 180 and x >= 130:
                    ldl_after_180.add(pid)
                if delta > 0 and x > 100:
                    ldl_after_100.add(pid)

        cases = [
            (
                "How many patients were under 65 at their first metformin prescription?",
                aged("metformin", 0, 64),
            ),
            (
                "How many patients were 65 or younger when they started lisinopril?",
                aged("lisinopril", 0, 65),
            ),
            ("Patients aged > 60 starting simvastatin", aged("simvastatin", 61, 130)),
            (
                "How many patients aged 18+ started metformin?",
                aged("metformin", 18, 130),
            ),
            ("How many diabetics were never prescribed metformin?", dm - met),
            ("How many patients have HTN but not diabetes?", htn - dm),
            ("How many patients have T2DM or HTN?", dm | htn),
            (
                "How many patients had an A1c of 7% or higher after starting metformin?",
                a1c_after_7,
            ),
            ("LDL >= 130 mg/dL within 180 days of starting simvastatin", ldl_after_180),
            (
                "How many patients had LDL below 100 mg/dL in the 90 days before starting simvastatin?",
                ldl_before_90,
            ),
            ("How many patients started simvastatin after an LDL test?", ldl_before),
            ("How many metformin users had HbA1c between 5 and 7?", met & a1c_band),
            ("How many patients had a glucose test?", None),
            ("Patients prescribed oxycodone and acetaminophen in the same pill", combo),
            ("Patients taking metformin or lisinopril", met | lis),
            ("Patients with diabetes and high blood pressure", dm & htn),
            ("Patients with diabetes who did not receive metformin", dm - met),
            ("Patients on metformin with HbA1c not above 7%", None),
            ("Patients with diabetes before metformin and an HbA1c test", None),
            (
                "Patients with diabetes and metformin but no HbA1c within 90 days",
                (dm & met) - a1c_after_90,
            ),
            (
                "How many patients had LDL > 100 mg/dL following their first simvastatin prescription?",
                ldl_after_100,
            ),
            ("How many patients have diabetes and", None),
            ("How many metformin users had HbA1c at least", None),
            ("Patients who started metformin then had an A1c test", a1c_after),
            ("Patients with diabetes without hypertension and metformin", None),
            ("Patients with diabetes with no recorded hypertension", dm - htn),
            (
                "How many patients were prescribed both metformin and lisinopril?",
                met & lis,
            ),
            (
                "How many patients with diabetes had their first HbA1c > 7% after metformin?",
                dm & first_after,
            ),
            ("How many patients had HbA1c > 7% prior to metformin?", a1c_before_7),
            (
                "How many patients with diabetes had HbA1c > 7% on the same day as metformin?",
                None,
            ),
            (
                "(diabetes OR hypertension) AND (metformin OR lisinopril)",
                (dm | htn) & (met | lis),
            ),
            ("diabetes AND NOT (metformin OR lisinopril)", dm - (met | lis)),
            (
                "(diabetes and metformin) or (hypertension and lisinopril)",
                (dm & met) | (htn & lis),
            ),
            (
                "diabetes and (hypertension or (metformin and not lisinopril))",
                dm & (htn | (met - lis)),
            ),
            ("metformin AND NOT (hypertension AND diabetes)", met - (htn & dm)),
            ("diabetes OR hypertension AND metformin", dm | (htn & met)),
            ("first-ever HbA1c between 5.7% and 6.4%", first_band),
            ("first LDL 70-100 mg/dL", first_ldl),
            (
                "(diabetes or hypertension) and first LDL between 70 and 100 mg/dL after starting simvastatin",
                (dm | htn) & first_ldl_after,
            ),
            (
                "(diabetes or hypertension) and HbA1c between 5.7% and 6.4%",
                (dm | htn) & any_band,
            ),
        ]
        for question, expected in cases:
            with case.subTest(question=question):
                reply = api.post("/api/ask", json={"question": question}).json()
                if expected is None:
                    case.assertEqual(reply["source"], "clarify")
                    case.assertNotIn("plan", reply)
                    continue
                case.assertEqual(reply["source"], "offline")
                sql, args = compile_plan(Plan.model_validate(reply["plan"]))
                actual = {pid for (pid,) in db.execute(sql, args).fetchall()}
                # Keep pseudonyms out of assertion output, even on failure.
                case.assertTrue(actual == expected)
                result = api.post("/api/advanced", json=reply["plan"]).json()
                if result["status"] == "suppressed":
                    case.assertEqual(result, {"status": "suppressed"})
                else:
                    case.assertGreaterEqual(len(expected), 10)
                    case.assertEqual(
                        result, {"status": "ok", "patients": len(expected)}
                    )
