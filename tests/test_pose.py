"""Run from the repository root: python -m unittest discover tests"""
import json
import re
import sys
import unittest
import xml.dom.minidom
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills/human-pose/scripts"))
from posekit.contacts import touch                           # noqa: E402
from posekit.draw import _seam_runs                          # noqa: E402
from posekit.skeleton import FOREARM, SHANK, THIGH, UPPER_ARM, PoseError  # noqa: E402
from posekit.vec import length, sub                          # noqa: E402
from render import PRESETS, Figure, _plain, expand, load_preset, render                   # noqa: E402

SIDE = ["three-quarter", "left"]


def warnings(**spec):
    return " | ".join(Figure({"views": SIDE, **spec}).warnings)


def exercise_report(job):
    return render({"preset": job[0], "body": job[1], "size": 200})[1]


def preset_report(job):
    name, body = job
    views = ["three-quarter"] if (PRESETS / "asanas" / f"{name}.json").exists() else SIDE
    fig = Figure({"preset": name, "body": body, "views": views})
    bones = [(length(sub(fig.joints[f"{a}_{s}"][0], fig.joints[f"{b}_{s}"][0])), want * fig.height) for s in "lr"
             for a, b, want in (("shoulder", "elbow", UPPER_ARM), ("elbow", "wrist", FOREARM),
                                ("hip", "knee", THIGH), ("knee", "ankle", SHANK))]
    return fig.warnings, bones


class Presets(unittest.TestCase):
    def test_every_preset_is_clean_on_both_bodies(self):
        jobs = [(p.stem, body) for p in PRESETS.rglob("*.json") if p.parent.name != "exercises" for body in ("male", "female")]
        self.assertGreaterEqual(len(jobs), 90)
        with ProcessPoolExecutor() as pool:
            for job, (found, bones) in zip(jobs, pool.map(preset_report, jobs)):
                with self.subTest(job):
                    self.assertEqual(found, [])
                    for length_now, want in bones:
                        self.assertAlmostEqual(length_now, want, places=6)

    def test_presets_are_found_by_any_name(self):
        for name, file in (("Adho Mukha Śvānāsana", "downward-dog"), ("tree pose", "tree"), ("Warrior II", "warrior-2"),
                           ("VIRABHADRASANA I", "warrior-1"), ("Savasana", "supine"), ("push up", "push-up")):
            with self.subTest(name):
                self.assertEqual(load_preset(name), load_preset(file))
        owners = {}                              # one name must not mean two poses
        for p in PRESETS.rglob("*.json"):
            for name in {_plain(n) for n in (p.stem, *json.loads(p.read_text(encoding="utf-8")).get("names", []))}:
                self.assertEqual(owners.setdefault(name, p.stem), p.stem, name)

    def test_plank_rests_on_the_forearms(self):
        for body in ("male", "female"):
            solids = Figure({"preset": "plank", "body": body}).solids
            low = min(p[1] for s in solids if s.name.startswith("forearm") for p in s.points)
            self.assertLess(abs(low), .02)

    def test_both_sides_override_one_sided_preset(self):
        pose = Figure({"preset": "lunge", "pose": {"elbow": 20}}).pose
        self.assertEqual((pose["elbow_l"]["flexion"], pose["elbow_r"]["flexion"]), (20, 20))
        pose = Figure({"preset": "lunge", "contacts": {"foot": None, "toes": None}, "pose": {"knee": 50}}).pose
        self.assertEqual((pose["knee_l"]["flexion"], pose["knee_r"]["flexion"]), (50, 50))


class Contacts(unittest.TestCase):
    def test_hands_reach_given_points(self):
        spots = {"hand_l": [.25, 1.3, .35], "hand_r": [-.25, 1.75, .2]}
        fig = Figure({"preset": "standing", "contacts": spots, "views": SIDE})
        for name, spot in spots.items():
            self.assertLess(length(sub(touch(fig.joints, name, False, fig.height)[0], spot)), .002)
        self.assertEqual(fig.warnings, [])

    def test_foot_on_a_step_is_level(self):
        fig = Figure({"preset": "standing", "contacts": {"foot_l": [.1, .3, .3]},
                                         "balance": False})
        self.assertLess(length(sub(touch(fig.joints, "foot_l", True, fig.height)[0], (.1, .3, .3))), .002)
        self.assertAlmostEqual(fig.joints["ankle_l"][1][1][1], 1, places=6)
        self.assertEqual(fig.warnings, [])

    def test_a_short_arm_does_not_sink_the_body(self):
        found = warnings(preset="staff", contacts={"hand": "floor"}, pose={"shoulder": {"abduction": 80}, "elbow": 0})
        self.assertIn("left hand misses its contact", found)
        self.assertNotIn("under the floor", found)

    def test_out_of_reach_is_reported(self):
        self.assertIn("left hand misses its contact",
                      warnings(preset="standing", contacts={"hand_l": [.3, 1.2, 2]}))


class Checks(unittest.TestCase):
    def test_bad_poses_are_reported(self):
        for text, spec in {
            "left elbow flexion is 170": {"pose": {"elbow_l": 170}},
            "right knee flexion is -20": {"pose": {"knee_r": -20}},
            "left hip flexion is 130": {"pose": {"hip_l": 130}},
            "behind the back": {"pose": {"shoulder_l": -100}},
            "the weight falls": {"pose": {"pelvis": 35}},
            "left foot is 13 cm under the floor": {"pose": {"ankle_l": -50}, "ground": False},
            "right hand goes through the trunk": {"contacts": {"hand_r": [-.02, 1.0, 0]}},
            "left hand goes through the head": {"contacts": {"hand_l": [0, 1.62, .02]}},
            "points at the viewer in view 'front'": {"pose": {"shoulder_l": 90, "hand_l": "open"},
                                                     "views": ["front"]},
        }.items():
            with self.subTest(text):
                self.assertIn(text, warnings(**spec))


class Input(unittest.TestCase):
    def test_mistakes_are_explained(self):
        for spec in ({"preset": "sqat"}, {"body": "x"}, {"views": ["up"]}, {"pose": []}, {"pose": {"knees": 3}},
                     {"pose": {"knee": "bent"}}, {"contacts": {"elbow": "floor"}}, {"contacts": {"hand": [1, 2]}}):
            with self.subTest(spec), self.assertRaises(PoseError):
                Figure(spec)

    def test_prop_mistakes_are_explained(self):
        for spec in ({"props": {}}, {"props": [{"type": "sofa"}]}, {"props": [{"type": "chair", "colour": 1}]},
                     {"props": [{"type": "chair"}, {"type": "chair"}]}, {"props": [{"type": "box", "size": [1, 0, 1]}]},
                     {"props": [{"type": "barbell"}]}, {"props": [{"type": "dumbbell", "at": "back"}]},
                     {"on": "chair"}, {"props": [{"type": "chair", "at": [3, 0]}], "on": "chair"},
                     {"contacts": {"hand": "table"}}, {"props": [{"type": "wall"}], "contacts": {"hand": "wall"}}):
            with self.subTest(spec), self.assertRaises(PoseError):
                Figure(spec)
        for frames in ([], {}, [1], [{"preset": "x"}]):
            with self.subTest(frames), self.assertRaises(PoseError):
                render({"frames": frames})


class Props(unittest.TestCase):
    def test_sitting_figure_rests_on_the_seat(self):
        for height in (.40, .50):
            fig = Figure({"preset": "sitting", "on": "chair", "views": SIDE,
                          "props": [{"type": "chair", "size": [.42, height, .42]}]})
            low = min(p[1] for s in fig.solids for p in s.points if abs(p[0]) < .21 and abs(p[2]) < .21)
            self.assertAlmostEqual(low, height, delta=.01)
            self.assertEqual(fig.warnings, [])

    def test_hands_hold_the_bar_and_lean_on_the_table(self):
        fig = Figure({"props": [{"type": "barbell", "at": [0, 1.3, .4], "grip": .5}], "contacts": {"hand": "barbell"}})
        for s, x in (("l", .25), ("r", -.25)):
            self.assertLess(length(sub(touch(fig.joints, f"hand_{s}", False, fig.height)[0], (x, 1.3, .4))), .002)
        fig = Figure({"props": [{"type": "table", "at": [0, .62], "size": [1.2, 1, .7]}], "contacts": {"hand": "table"},
                      "pose": {"shoulder": 25, "elbow": 45}, "views": SIDE})
        self.assertAlmostEqual(touch(fig.joints, "hand_l", True, fig.height)[0][1], 1, places=3)
        self.assertEqual(fig.warnings, [])

    def test_body_inside_furniture_is_reported(self):
        self.assertIn("goes through the wall", warnings(props=[{"type": "wall"}]))


class Sequences(unittest.TestCase):
    def test_planted_feet_stay_and_carry_the_body(self):
        a = Figure({"preset": "standing"})
        b = Figure({"preset": "standing"}, {"preset": "squat"}, a)
        for s in "lr":
            self.assertLess(length(sub(a.joints[f"ankle_{s}"][0], b.joints[f"ankle_{s}"][0])), .004)
        self.assertLess(b.root[2], a.root[2] - .1)      # the hips go back

    def test_frames_have_captions(self):
        frames = [{"caption": "Up <1>"}, {"preset": "squat", "caption": "Down"}]
        canvas, _ = render({"frames": frames, "size": 200})
        text = "".join(n.firstChild.data for n in xml.dom.minidom.parseString(canvas.svg()).getElementsByTagName("text"))
        self.assertIn("1. Up <1>", text)
        self.assertIn("2. Down", text)


class Examples(unittest.TestCase):
    def test_a_seam_is_found_only_inside_the_other_part(self):
        def square(x):
            return [(x, -1), (x + 2, -1), (x + 2, 1), (x, 1)]
        runs = _seam_runs([square(-1)], [square(0), square(50)], (1, 0), .5, .1)
        self.assertEqual({round(p[0], 6) for run in runs for p in run}, {1})
        self.assertEqual(_seam_runs([square(-1)], [square(50)], (1, 0), .5, .1), [])

    def test_svg_is_valid(self):
        canvas, _ = render({"preset": "standing", "views": ["front"], "size": 200})
        xml.dom.minidom.parseString(canvas.svg())

    def test_every_example_loads(self):
        for f in (ROOT / "examples").rglob("*.json"):
            with self.subTest(f.name):
                render({**json.loads(f.read_text(encoding="utf-8")), "size": 200})

    def test_documented_specs_are_clean(self):
        text = (ROOT / "skills/human-pose/SKILL.md").read_text(encoding="utf-8") + (
            ROOT / "skills/human-pose/references/pose-format.md").read_text(encoding="utf-8")
        specs = re.findall(r"```json\n(.*?)```", text, re.S)
        self.assertGreaterEqual(len(specs), 3)
        for spec in specs:
            with self.subTest(spec[:40]):
                self.assertEqual(render({"views": ["three-quarter"], **json.loads(spec)})[1], [])


class Exercises(unittest.TestCase):
    def test_every_exercise_is_clean_on_both_bodies(self):
        jobs = [(p.stem, body) for p in (PRESETS / "exercises").glob("*.json") for body in ("male", "female")]
        self.assertGreaterEqual(len(jobs), 100)
        with ProcessPoolExecutor() as pool:
            for job, found in zip(jobs, pool.map(exercise_report, jobs)):
                with self.subTest(job):
                    self.assertEqual(found, [])

    def test_a_spec_changes_an_exercise(self):
        out = expand({"preset": "Dead bug", "body": "female", "frames": [{"caption": "Uno"}, {"pose": {"knee": 20}}]})
        self.assertEqual((out["body"], out["frames"][0]["caption"]), ("female", "Uno"))
        self.assertEqual(out["frames"][1]["pose"], {"shoulder_r": 172, "hip_l": 12, "knee": 20})
        self.assertIn("switch sides", out["frames"][1]["caption"])
        for spec in ({"preset": "dead-bug", "frames": [{}]}, {"frames": [{"preset": "dead-bug"}]}):
            with self.subTest(spec), self.assertRaises(PoseError):
                render(spec)

    def test_a_body_in_the_air_hangs_from_its_hands(self):
        spec = {"ground": False, "contacts": {"hand": "barbell"}, "pose": {"shoulder": {"flexion": 172, "abduction": 14}}}
        feet = [min(p[1] for s in Figure({**spec, "props": [{"type": "barbell", "at": [0, y, 0], "grip": 0.6}]}).solids
                    for p in s.points) for y in (2.4, 2.9)]
        self.assertGreater(feet[0], .1)
        self.assertAlmostEqual(feet[1] - feet[0], .5, places=2)

    def test_every_height_can_be_drawn(self):
        for height in (1.2, 1.55, 1.83, 1.9, 2.1):
            Figure({"height": height})


if __name__ == "__main__":
    unittest.main()
