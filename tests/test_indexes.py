import json, unittest
from pathlib import Path
from core import indexes as ix
from core.config import ARCHIVE, DAILY, Problem

F = Path(__file__).parent / "fixtures"
TOPICS = {"web": {"label": "Web", "index": "web-index.md"}, "3d": {"label": "3D and games", "index": "3d/INDEX.md"}, "marketing": {"label": "Marketing", "index": "marketing-index.md"}, "saas": {"label": "SaaS", "index": "saas-index.md"}, "video": {"label": "Video", "index": "video-index.md"}}
TEXTS = {t: (F / "indexes" / f"{t}.md").read_bytes().decode() for t in TOPICS}
SKILLS = json.loads((F / "skills.json").read_text(encoding="utf-8")); KNOWN = {n: s["place"] for n, s in SKILLS.items()}
HOME = "C:\\Users\\example\\.agents"
folder = lambda n, p: f"{HOME}\\skills\\{n}" if p == DAILY else f"{HOME}\\skill-vault\\{p}\\{n}"
def edit(moves, answers=None, texts=TEXTS, about=None):
    return ix.edit(texts, TOPICS, {n: (KNOWN.get(n, ARCHIVE), to) for n, to in moves.items()}, KNOWN, folder, answers or {}, about or {n: f"About {n}." for n in moves})
def line(text, start): return next((l for l in text.split("\n") if l.startswith(start)), None)

class EveryMove(unittest.TestCase):
    def test_all_skills_to_all_places_change_only_the_expected_lines(self):
        count = {}
        for n in KNOWN:
            for to in (DAILY, ARCHIVE, *TOPICS):
                if to == KNOWN[n]: continue
                new, items = edit({n: to})
                for t, before in TEXTS.items():
                    a = before.split("\n"); b = new[t].split("\n"); gone, put, added = set(), {}, []
                    for i in (x for x in items if x["topic"] == t):
                        if i["kind"] == "add": added.append(i["new"])
                        elif i["kind"] == "auto" and i["new"] is None: gone.add(i["line"] - 1)
                        elif i["kind"] == "auto": put[i["line"] - 1] = i["new"]
                    want = [put.get(k, l) for k, l in enumerate(a) if k not in gone]
                    rest = list(b)
                    if added:
                        rest.remove(added[0])
                        if "## Newly filed" in rest and "## Newly filed" not in want: k = rest.index("## Newly filed"); del rest[k - 1:k + 2]
                    self.assertEqual(want, rest, (n, to, t))
                    self.assertEqual(before.endswith("\n"), new[t].endswith("\n"))
                if to == ARCHIVE: k = "ask" if any(i["open"] for i in items) else "auto" if any(i["kind"] == "auto" for i in items) else "none"; count[k] = count.get(k, 0) + 1
        self.assertEqual(sum(count.values()), len(KNOWN)); print("archive:", count)

class Lines(unittest.TestCase):
    def test_a_new_line_he_does_not_want(self):
        new, items = edit({"threejs": "web"}, {"add-web-threejs": {"do": "remove"}}); item = next(i for i in items if i["kind"] == "add")
        self.assertIsNone(item["final"]); self.assertIn("`threejs`", item["new"]); self.assertNotIn(item["new"], new["web"])
    def test_daily_to_a_topic_with_a_mark(self):
        new, items = edit({"copywriting": "marketing"})
        self.assertEqual([], [i for i in items if i["open"]])
        self.assertTrue(line(new["web"], "- `copywriting` (m): ")); self.assertTrue(line(new["marketing"], "- `copywriting`: "))
    def test_place_without_a_mark_is_a_question(self):
        new, items = edit({"copywriting": "web"}); q = [i for i in items if i["open"]]
        self.assertEqual(["marketing"], [i["topic"] for i in q]); self.assertIn("`copywriting` (in the Web folder): ", q[0]["new"]); self.assertEqual(TEXTS["marketing"], new["marketing"])
    def test_paid_stays(self):
        new, _ = edit({"image-generator": DAILY}); self.assertTrue(line(new["web"], "- `image-generator` (n) (paid): "))
    def test_table_is_a_question_and_own_line_goes(self):
        new, items = edit({"genjutsu": "3d"}); q = [i for i in items if i["open"]]
        self.assertEqual(1, len(q)); self.assertTrue(q[0]["old"].startswith("| Very creative site")); self.assertIsNone(line(new["web"], "- `genjutsu`")); self.assertTrue(line(new["3d"], "- `genjutsu`: About genjutsu"))
    def test_answers(self):
        q = next(i for i in edit({"genjutsu": ARCHIVE})[1] if i["open"])
        self.assertEqual("| Very creative site | `frontend-design` or `impeccable` (n) |", q["new"])
        for a, want in (({"do": "keep"}, q["old"]), ({"do": "text", "text": "| Mine | x |"}, "| Mine | x |"), ({"do": "remove"}, None)):
            new, items = edit({"genjutsu": ARCHIVE}, {q["key"]: a})
            self.assertEqual([], [i for i in items if i["open"]]); lines = new["web"].split("\n")
            self.assertEqual(want is not None, want in lines) if want else self.assertNotIn(q["old"], lines)
        with self.assertRaises(Problem): edit({"genjutsu": ARCHIVE}, {q["key"]: {"do": "text", "text": "a\n- `evil`: x"}})
    def test_automatic_line_can_be_removed_or_edited(self):
        a = next(i for i in edit({"copywriting": "marketing"})[1] if i["topic"] == "web")
        self.assertIsNone(line(edit({"copywriting": "marketing"}, {a["key"]: {"do": "remove"}})[0]["web"], "- `copywriting`"))
    def test_two_skills_in_one_line_ask_once(self):
        _, items = edit({"gsap-core": DAILY, "gsap-react": DAILY}); q = [i for i in items if i["open"]]
        self.assertEqual([["gsap-core", "gsap-react"]], [i["skills"] for i in q]); self.assertIn("`gsap-core` (n)", q[0]["new"]); self.assertIn("`gsap-react` (n)", q[0]["new"])
    def test_answer_is_not_reused_for_another_place(self):
        k = lambda to: {i["key"] for i in edit({"genjutsu": to})[1] if i["open"]}
        self.assertFalse(k("3d") & k(ARCHIVE)); self.assertEqual(k("3d"), k("3d"))
    def test_archiving_the_seo_pack_asks_about_its_rows(self):
        q = [i for i in edit({"claude-seo": ARCHIVE})[1] if i["open"]]
        self.assertEqual(10, len(q)); self.assertEqual(9, sum("(seo)" in i["old"] and i["new"] is None for i in q))
        moved = [i for i in edit({"claude-seo": "saas"})[1] if i["open"]]
        self.assertEqual(1, len(moved)); self.assertIn("skill-vault\\saas\\claude-seo\\skills", moved[0]["new"])
    def test_saas_gets_a_table_row_before_the_row_without_a_skill(self):
        new, items = edit({"favicon": "saas"}, about={"favicon": "Icons | and more. Second."}); rows = [l for l in new["saas"].split("\n") if l.startswith("|")]
        self.assertEqual("| Icons / and more | `favicon` |", rows[-2]); self.assertTrue(rows[-1].startswith("| n8n"))
    def test_video_gets_newly_filed_twice_in_a_row(self):
        new, _ = edit({"favicon": "video", "cro": "video"}); self.assertTrue(new["video"].endswith("\n\n## Newly filed\n\n- `favicon`: About favicon\n- `cro`: About cro\n"))
    def test_part_and_summary_can_be_chosen(self):
        new, _ = edit({"threejs": "web"}, {"add-web-threejs": {"part": "media", "text": "My words"}})
        ls = new["web"].split("\n"); self.assertEqual("- `threejs`: My words", ls[ls.index("- `exploded-view`: interactive 3D view of how a product is built") + 1])
    def test_a_line_that_says_the_place_in_words(self):
        r = lambda dst, label, topic="marketing": ix.retag("- For data, use `lgpd` in the SaaS index", "lgpd", dst, topic, label, {}, "SaaS")
        self.assertEqual("- For data, use `lgpd` in the Web index", r("web", "Web")); self.assertEqual("- For data, use `lgpd` in the daily list", r(DAILY, "")); self.assertEqual("- For data, use `lgpd`", r("web", "Web", "web"))
    def test_no_guess_when_the_words_match_too_little(self):
        new, items = edit({"threejs": "web"}, about={"threejs": "Zebra umbrella"}); self.assertEqual("Newly filed", next(i["part"] for i in items if i["kind"] == "add")); self.assertTrue(new["web"].endswith("- `threejs`: Zebra umbrella\n"))
    def test_the_empty_list_of_a_new_topic_is_used(self):
        text = ix.new_index("Music", "Music and sound", "C:\\x", "C:\\y"); self.assertEqual("Skills", ix.best_part(text, "anything at all")); new = ix.add_line(text, "Skills", "cro", "About it")[0]
        self.assertTrue(new.endswith("## Skills\n\n- `cro`: About it\n"), new); self.assertEqual(text, "".join(l for l in new.splitlines(True) if "cro" not in l).removesuffix("\n")); self.assertNotIn(ix.NEW, new)
    def test_plain_words_are_only_a_note(self):
        t = {"web": "# W\n\n- `x`: uses motion well\n"}
        _, items = ix.edit(t, {"web": TOPICS["web"]}, {"motion": ("web", ARCHIVE)}, {"motion": "web", "x": "web"}, folder, {}, {}); self.assertEqual(["note"], [i["kind"] for i in items])
    def test_file_without_final_line_break(self):
        t = {**TEXTS, "web": TEXTS["web"].rstrip("\n")}; self.assertFalse(edit({"favicon": DAILY}, texts=t)[0]["web"].endswith("\n"))

class Routers(unittest.TestCase):
    L = "- A: `C:\\x\\skill-vault\\web-index.md`"; N = "- New: `C:\\x\\skill-vault\\new-index.md`"
    def test_only_inside_the_marks(self):
        t = f"{self.L}\n<s>\n{self.L}\n{self.L}\nrest\n<e>\n{self.L}\n"
        self.assertEqual(f"{self.L}\n<s>\n{self.L}\n{self.L}\n{self.N}\nrest\n<e>\n{self.L}\n", ix.add_topic_line(t, self.N, "<s>", "<e>"))
    def test_unclear_places_are_refused(self):
        for t in ("<s>\nx\n<e>", f"<s><s>\n{self.L}\n<e>", f"<s>\n{self.L}\n", f"<s>\n{self.L}\nx\n{self.L}\n<e>"): self.assertIsNone(ix.add_topic_line(t, self.N, "<s>", "<e>"), t)
    def test_crlf(self): self.assertEqual(f"{self.L}\r\n{self.N}\r\nx\r\n", ix.add_topic_line(f"{self.L}\r\nx\r\n", self.N))
    def test_topics_file_keeps_its_form(self):
        real = (F / "topics.json").read_text(encoding="utf-8"); self.assertEqual(real, ix.topics_text(json.loads(real)))

class Merge(unittest.TestCase):
    A = b"\n".join(b"line %d" % i for i in range(30))
    def test_edits_elsewhere_stay(self):
        new = self.A.replace(b"line 10\n", b""); now = new.replace(b"line 25", b"mine")
        self.assertEqual(self.A.replace(b"line 25", b"mine"), ix.merge(new, self.A, now))
    def test_two_neighbors_removed(self):
        new = self.A.replace(b"line 10\nline 11\n", b""); self.assertEqual(b"top\n" + self.A, ix.merge(new, self.A, b"top\n" + new))
    def test_same_place_edited_or_repeated_is_refused(self):
        new = self.A.replace(b"line 10", b"LINE"); self.assertIsNone(ix.merge(new, self.A, new.replace(b"LINE", b"other")))
        self.assertIsNone(ix.merge(new, self.A, new + b"\n" + new))

if __name__ == "__main__": unittest.main()
