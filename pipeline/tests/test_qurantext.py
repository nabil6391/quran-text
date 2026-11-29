"""Unit tests for the pieces where a silent mistake would corrupt the index.

Run with:  python3 -m unittest discover -s pipeline/tests
"""

import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from qurantext.align import (WRITTEN_JOINED, Column, _distribute,  # noqa: E402
                            _pair_by_letters, merge)
from qurantext.build import (STATUS_ALIF, STATUS_IDENTICAL,     # noqa: E402
                            STATUS_RASM, Word,
                            classify)
from qurantext.normalize import (fold_notation, forms, pointed, rasm, rasm_plene,  # noqa: E402
                                plain, split_by_rasm, split_trailing_signs,
                                unpositioned)
from qurantext.report import _difference_is_length                 # noqa: E402
from qurantext.validate import check_alif_splits                    # noqa: E402
from qurantext.tokenize import Token, tokenize_ayah             # noqa: E402
from qurantext.rasm_imlai import _pair                              # noqa: E402
from qurantext.layout import Place                              # noqa: E402
from qurantext.mushaf import _marks, _starts, numbering, printed_words  # noqa: E402
from qurantext import stamp                                  # noqa: E402
from qurantext.counting import attributed_system_id               # noqa: E402
from qurantext.validate import (check_numbering, check_positions,  # noqa: E402
                                check_printed_text, printed_text, release_text)
from qurantext.sources import Ayah                                # noqa: E402
from qurantext.normalize import contributes_to_rasm              # noqa: E402


def tok(rasm_: str, surah: int = 1) -> Token:
    return Token(surah=surah, ayah=1, position=1, rasm_uthmani=rasm_, folded=rasm_,
                 pointed=rasm_, rasm=rasm_, rasm_plene=rasm_, plain=rasm_)


def real(word: str) -> Token:
    """A token with every form derived from ``word``, as the build makes it."""
    f = forms(word)
    return Token(surah=1, ayah=1, position=1, rasm_uthmani=f["rasm_uthmani"], folded=f["folded"],
                 pointed=f["pointed"], rasm=f["rasm"],
                 rasm_plene=f["rasm_plene"], plain=f["plain"])


class TestNormalize(unittest.TestCase):
    def test_rasm_folds_alef_forms(self):
        # Every alif spelling must collapse, or the riwāyāt will not align.
        for word in ["ٱللَّهِ", "اِ۬للَّهِ", "ࡴ۬للَّهِ", "ࡵ۬للَّهِ"]:
            self.assertEqual(rasm(word), "الله", word)

    def test_rasm_drops_the_dots(self):
        # The codices were undotted, so one rasm carries both qiraahs and the
        # word keeps one ID.  The qiraah itself survives in `pointed`.
        self.assertEqual(rasm("تَعۡمَلُونَ"), rasm("يَعۡمَلُونَ"))
        self.assertEqual(rasm("تَعۡمَلُونَ"), "ٮعملوں")
        self.assertNotEqual(pointed("تَعۡمَلُونَ"), pointed("يَعۡمَلُونَ"))

    def test_dots_part_company_at_the_end_of_a_word(self):
        # ب ت ث ن ي share a tooth medially only; final ن and ي keep their tails.
        self.assertEqual(rasm("نَبَتَ")[:-1], "ٮٮ")
        self.assertNotEqual(rasm("مِن"), rasm("مِي"))

    def test_rasm_drops_hamzah(self):
        # Hamzah is 8th-century notation, not part of the codices.  Warsh's
        # yeh-barree-with-hamzah and Ḥafṣ's hamzah-on-yeh are one word.
        self.assertEqual(rasm("يَسۡتَهۡزِئُ"), rasm("يَسْتَهْزِۓُ"))
        self.assertEqual(rasm("هَٰٓؤُلَآءِ"), rasm("هَٰؤُلَآࢇ"))

    def test_the_omitted_alif_is_not_on_the_line(self):
        # A superscript alef is by definition an alef the scribe did not write.
        # ملك is the skeleton that carries both مَٰلِكِ and مَلِكِ — the ḥadhf
        # al-alif that lets one muṣḥaf serve seven riwāyāt — so folding it to a
        # letter invents a disagreement between codices that agree.
        self.assertEqual(rasm("مَٰلِكِ"), rasm("مَلِكِ"))
        self.assertEqual(rasm("دِفَٰعُ"), rasm("دَفۡعُ"))
        self.assertEqual(rasm("ٱلرِّيَٰحَ"), rasm("ٱلرِّيحَ"))
        self.assertEqual(rasm("طَٰٓئِراَۢ"), rasm("طَيۡرَۢا"))

    def test_the_qiraah_keeps_the_a_that_the_line_does_not(self):
        # The ā is real, it is just not written: `pointed` spells the word as
        # it is recited, so مَٰلِكِ and مَلِكِ stay two qiraahs of one rasm.
        self.assertNotEqual(pointed("مَٰلِكِ"), pointed("مَلِكِ"))
        self.assertEqual(pointed("مَٰلِكِ"), "مالك")

    def test_v2_open_tanwin_folds_to_the_tanwin_it_writes(self):
        # Dūrī's 2022 (V20) file reuses U+0657 for open tanwīn al-fatḥ and U+065E
        # for al-ḍamm.  Folded the other way round, هُدٗى became هُدࣱى, a spelling
        # no riwāyah has, and 4,250 words differed only in Dūrī's notation (#67).
        self.assertEqual(fold_notation("هُدٗى"), fold_notation("هُدࣰى"))
        self.assertEqual(fold_notation("مَرَضٗا"), fold_notation("مَرَضࣰا"))
        self.assertEqual(fold_notation("عَظِيمٞ"), fold_notation("عَظِيمࣱ"))
        self.assertEqual(fold_notation("شَيۡءٖ"), fold_notation("شَيۡءࣲ"))
        self.assertNotEqual(fold_notation("هُدٗى"), fold_notation("هُدࣱى"))

    def test_a_dagger_on_an_alef_already_there_adds_nothing(self):
        self.assertEqual(pointed("ءَامَنُواْ"), pointed("اٰمَنُواْ"))
        self.assertEqual(rasm("ءَامَنُواْ"), rasm("اٰمَنُواْ"))

    def test_plene_and_defective_are_told_apart_from_a_real_difference(self):
        # The two typesettings disagree in both directions about which ā to put
        # on the line, so the bare rasm alone cannot tell that difference of
        # hand from a difference of codex.  `rasm_plene` is what does.
        self.assertNotEqual(rasm("هَٰرُوتَ"), rasm("هَارُوتَ"))
        self.assertEqual(rasm_plene("هَٰرُوتَ"), rasm_plene("هَارُوتَ"))
        self.assertEqual(rasm_plene("مُبَٰرَك"), rasm_plene("مُبَارَك"))
        # A letter one codex has and another does not survives both.
        self.assertNotEqual(rasm("قُلۡ"), rasm("قَالَ"))
        self.assertNotEqual(rasm_plene("قُلۡ"), rasm_plene("قَالَ"))

    def test_adjacent_alefs_are_not_welded(self):
        # Bazzī's لَأُاْقۡسِمُ is لَآ + أُقۡسِمُ printed as one word: the two alefs are
        # separate letters, and collapsing them would break 75:1.
        self.assertEqual(rasm("لَأُاْقۡسِمُ"), rasm("لَآ") + rasm("أُقۡسِمُ"))

    def test_dagger_standing_in_for_a_suppressed_hamzah_is_not_an_alef(self):
        # Warsh's tashīl drops the hamzah of أَرَءَيۡتَ and leaves its madd on a
        # dagger alif.  A madd with no hamzah after it is notating a hamzah, not
        # an ā — so it is not a letter even in the form that spells the qiraah.
        self.assertEqual(rasm("أَرَءَيۡتَ"), rasm("ࡰرَٰٓيْتَ"))
        self.assertEqual(pointed("أَرَءَيۡتَ"), pointed("ࡰرَٰٓيْتَ"))
        self.assertEqual(rasm("أَرَءَيۡتَكُمۡ"), rasm("أَرَٰ۬يْتَكُمْ"))

    def test_a_madd_that_does_have_its_hamzah_is_still_an_alef(self):
        # Where the hamzah is present the dagger is a genuine ā, so it belongs
        # to the qiraah — and to `rasm_plene`, which is what makes Ḥafṣ's
        # إِسۡرَٰٓءِيلَ and Warsh's إِسْرَآءِيلَ one spelling of one word.
        self.assertEqual(pointed("إِسۡرَٰٓءِيلَ"), pointed("إِسْرَآءِيلَ"))
        self.assertEqual(rasm_plene("إِسۡرَٰٓءِيلَ"), rasm_plene("إِسْرَآءِيلَ"))
        self.assertEqual(rasm("هَٰٓؤُلَآءِ"), rasm("هَٰؤُلَآࢇ"))

    def test_madd_lazim_over_a_shaddah_is_still_an_alef(self):
        # تَتَّبِعَٰٓنِّ and فَذَٰٓنِّكَ put the madd over a doubled letter, not a
        # hamzah: a real long ā, which other packages write on the line.
        self.assertEqual(pointed("تَتَّبِعَآنِّ"), pointed("تَتَّبِعَٰٓنِّ"))
        self.assertEqual(rasm_plene("فَذَٰنِكَ"), rasm_plene("فَذَٰٓنِّكَ"))

    def test_a_word_final_madd_is_not_a_letter_of_its_own(self):
        # عَلَىٰٓ is ʿalā and عَلَيَّ is ʿalayya — a real variant at 7:105, and a
        # variant of *qiraah*: both are written على, which is the point of the
        # skeleton.  Emitting the dagger as an extra alef made the word علىا.
        self.assertEqual(rasm("عَلَىٰٓ"), "على")
        self.assertEqual(rasm("عَلَىٰٓ"), rasm("عَلَيَّ"))
        self.assertNotEqual(pointed("عَلَىٰٓ"), pointed("عَلَيَّ"))
        # 34:17 نُجَٰزِي / يُجَٰزَىٰ: four letters, whichever way it is read.
        self.assertEqual(rasm("يُجَٰزَىٰ"), rasm("نُجَٰزِيٓ"))
        self.assertEqual(rasm("يُجَٰزَىٰ"), "ٮحرى")

    def test_rasm_keeps_real_letter_differences(self):
        # Bazzī reads قَالَ where the others read قُلۡ: different letters.
        self.assertNotEqual(rasm("قُلۡ"), rasm("قَالَ"))

    def test_madd_al_silah_is_a_vowel_not_a_letter(self):
        # Bazzī's ṣilat al-mīm is written superscript, so it is not part of the
        # rasm: عَلَيۡهِمُۥ and عَلَيۡهِمۡ are one word read two ways, and must align.
        self.assertEqual(rasm("عَلَيۡهِمُۥ"), rasm("عَلَيۡهِمۡ"))
        self.assertEqual(pointed("عَلَيۡهِمُۥ"), "عليهم")

    def test_superscript_yeh_is_a_letter_others_write_on_the_line(self):
        # ٱلنَّبِيِّۧنَ writes its second yāʾ superscript; Warsh prints it as ۑ.
        self.assertEqual(rasm("ٱلنَّبِيِّۧنَ"), rasm("ࡰ۬لنَّبِيِٕٓۑنَ"))

    def test_plain_spelling_expands_superscript_alef(self):
        self.assertEqual(plain("مَٰلِكِ"), "مالك")

    def test_waqf_is_peeled_not_dropped(self):
        word, waqf, sajdah_line, _ = split_trailing_signs("رَيۡبَۛ")
        self.assertEqual(waqf, "ۛ")
        self.assertFalse(sajdah_line)
        self.assertEqual(pointed(word), "ريب")

    def test_the_sajdah_line_is_peeled_from_inside_the_sajdah_mark(self):
        # 7:206 prints ``يَسۡجُدُونَۤ۩``: the line, then the sign.  Peeling the
        # waqf marks alone would strand the line inside the word.
        word, waqf, sajdah_line, _ = split_trailing_signs("يَسۡجُدُونَۤ۩")
        self.assertEqual(waqf, "۩")
        self.assertTrue(sajdah_line)
        self.assertEqual(pointed(word), "يسجدون")

    def test_notation_folding_unifies_releases(self):
        # The 2022 files write the KFGQPC sukūn head, the 2026 files a sukūn.
        self.assertEqual(forms("بِسۡمِ")["folded"], forms("بِسْمِ")["folded"])

    def test_notation_folding_decomposes_the_attached_alef(self):
        # ࡰ is one codepoint for what other releases write as alef + fathah.
        self.assertEqual(forms("ࡰلۡحَمۡدُ")["folded"], forms("اَلۡحَمۡدُ")["folded"])

    def test_the_editorial_sah_is_kept_but_never_compared(self):
        # U+08CC is printed by Warsh alone, and was the largest single source of
        # spurious differences in the corpus.  It stays in the text the release
        # prints and out of every form a comparison uses.
        self.assertIn("࣌", forms("وَمَارُوتَ࣌")["rasm_uthmani"])
        for form in ("folded", "pointed", "rasm", "rasm_plene", "plain"):
            self.assertEqual(forms("وَمَارُوتَ࣌")[form], forms("وَمَارُوتَ")[form], form)

    def test_notation_folding_ignores_tanwin_order(self):
        self.assertEqual(forms("حَطَبࣰا")["folded"], forms("حَطَباࣰ")["folded"])


class TestKashida(unittest.TestCase):
    """A kashida carrying a mark is a seat; one carrying nothing is decoration."""

    #: 9:120 ``يَطَـُٔونَ`` as the release writes it: ṭāʾ, its fatḥah, the seat,
    #: the hamzah, and the ḍammah that belongs to the hamzah.
    YATAUNA = "\u064a\u064e\u0637\u064e\u0640\u0654\u064f\u0648\u0646\u064e"

    def test_a_seat_is_kept_so_the_marks_stay_apart(self):
        kept = forms(self.YATAUNA)["rasm_uthmani"]
        self.assertIn("\u0640", kept)
        before, after = kept.split("\u0640")
        self.assertIn("\u064e", before)          # the fatḥah is the ṭāʾ's
        self.assertIn("\u064f", after)           # the ḍammah is the hamzah's
        self.assertIn("\u0654", after)

    def test_a_kashida_inside_a_word_is_kept_too(self):
        # ``لِّـجِبۡرِيلَ`` (2:97) prints one between the lām and the jīm.  It
        # carries no mark, and it is still the release's ink.
        self.assertIn("\u0640", forms("لِّـجِبۡرِيلَ")["rasm_uthmani"])
        self.assertEqual(rasm("مَالِـكِ"), rasm("مَالِكِ"))
        self.assertEqual(plain("مَالِـكِ"), plain("مَالِكِ"))

    def test_the_seat_is_not_a_letter(self):
        # It is ink, not rasm: the skeleton and the spelling are the same with
        # it and without it, so nothing downstream sees a new word.
        bare = self.YATAUNA.replace("\u0640", "")
        self.assertEqual(rasm(self.YATAUNA), rasm(bare))
        self.assertEqual(pointed(self.YATAUNA), pointed(bare))
        self.assertEqual(plain(self.YATAUNA), plain(bare))

    def test_deleting_the_seat_would_compose_a_letter_the_release_never_wrote(self):
        # ``سَيِّـَٔاتِ``: with the seat gone the yāʾ and the hamzah normalise
        # into ``ئ``, which no muṣḥaf prints.
        word = "\u0633\u064e\u064a\u0650\u0651\u0640\u064e\u0654\u0627\u062a\u0650"
        self.assertIn("\u064a", forms(word)["rasm_uthmani"])
        self.assertNotIn("\u0626", forms(word)["rasm_uthmani"])

    def test_a_seated_madd_is_still_a_long_a(self):
        # ``أَسَٰٓـُٔواْ`` (30:10): the dagger has its hamzah, on a seat, so it
        # is a written ā and not a suppressed hamzah.
        word = "\u0623\u064e\u0633\u064e\u0670\u0653\u0640\u064f\u0654\u0648\u0627\u0652"
        self.assertEqual(pointed(word), "اساوا")


class TestSplitByRasm(unittest.TestCase):
    def test_splits_a_word_printed_without_its_space(self):
        pieces = split_by_rasm("كَانُواْيَعۡمَلُونَ", [5, 7])
        self.assertEqual([pointed(p) for p in pieces], ["كانوا", "يعملون"])

    def test_marks_stay_with_the_letter_they_sit_on(self):
        pieces = split_by_rasm("قَتَرٞوَلَا", [3, 3])
        self.assertEqual(pieces[0], "قَتَرٞ")      # the tanwīn belongs to قتر
        self.assertEqual(pieces[1], "وَلَا")

    def test_a_kashida_is_not_a_letter(self):
        # It stays in the text, but a cut that treated it as one would end the
        # piece before it and hand the hamzah it seats to the next word.
        self.assertFalse(contributes_to_rasm("\u0640"))
        pieces = split_by_rasm("بـٔكَانُواْ", [1, 5])
        self.assertEqual(pieces, ["بـٔ", "كَانُواْ"])

    def test_round_trips(self):
        word = "وَمَالِيَ"
        self.assertEqual("".join(split_by_rasm(word, [3, 2])), word)


class TestControls(unittest.TestCase):
    """An invisible control the release wrote stays in the text and out of every
    comparison form, as the kashida does (``docs/known-issues.md`` §4)."""

    #: 60:12 in Warsh: يَٰٓأَيُّهَا with the right-to-left mark the release ends it with.
    WARSH_YAAYYUHA = "\u064a\u064e\u0670\u0653\u0623\u064e\u064a\u0651\u064f\u0647\u064e\u0627\u200f"
    #: 17:7 in Dūrī and Sūsī: a zero-width joiner where the others write a kashida.
    DURI_LIYASUU = "\u0644\u0650\u064a\u064e\u0633\u064f\u200d\u064f\u0654\u0648\u0627\u0652"
    HAFS_LIYASUU = "\u0644\u0650\u064a\u064e\u0633\u064f\u0640\u064f\u0654\u0648\u0627\u0652"

    def test_the_text_keeps_the_control(self):
        self.assertIn("\u200f", forms(self.WARSH_YAAYYUHA)["rasm_uthmani"])
        self.assertIn("\u200d", forms(self.DURI_LIYASUU)["rasm_uthmani"])

    def test_no_comparison_form_sees_it(self):
        bare = self.WARSH_YAAYYUHA[:-1]
        for name, f in (("rasm", rasm), ("rasm_plene", rasm_plene),
                        ("pointed", pointed), ("plain", plain)):
            with self.subTest(form=name):
                self.assertEqual(f(self.WARSH_YAAYYUHA), f(bare))
                self.assertNotIn("\u200f", f(self.WARSH_YAAYYUHA))

    def test_a_joiner_where_others_write_a_kashida_is_the_same_rasm(self):
        self.assertEqual(rasm(self.DURI_LIYASUU), rasm(self.HAFS_LIYASUU))
        self.assertEqual(pointed(self.DURI_LIYASUU), pointed(self.HAFS_LIYASUU))


class TestTokenize(unittest.TestCase):
    def test_division_symbol_is_not_a_word(self):
        toks = tokenize_ayah(2, 1, "۞ وَٱللَّهُ")
        self.assertEqual(len(toks), 1)
        self.assertTrue(toks[0].division)

    def test_sajdah_is_recorded_not_dropped(self):
        toks = tokenize_ayah(7, 206, "يَسۡجُدُونَۤ۩")
        self.assertEqual(len(toks), 1)
        self.assertTrue(toks[0].sajdah)
        self.assertEqual(toks[0].pointed, "يسجدون")

    def test_the_sajdah_line_is_its_own_layer(self):
        # ۤ is drawn over the words of the phrase; ۩ stands once at its end.
        # 13:15 prints the line two words before the sign, so a word can carry
        # the line and no sign.
        toks = tokenize_ayah(13, 15, "وَلِلَّهِۤ يَسۡجُدُۤ")
        self.assertEqual([t.sajdah_line for t in toks], [True, True])
        self.assertEqual([t.sajdah for t in toks], [False, False])
        self.assertEqual([t.rasm_uthmani for t in toks], ["وَلِلَّهِ", "يَسۡجُدُ"])


class TestAlign(unittest.TestCase):
    def test_identical_streams_share_every_column(self):
        columns = [Column(tokens={"a": tok(r)}) for r in ["ا", "ب", "ج"]]
        out = merge(columns, "b", [tok("ا"), tok("ب"), tok("ج")])
        self.assertEqual(len(out), 3)
        self.assertTrue(all(set(c.tokens) == {"a", "b"} for c in out))

    def test_a_joined_word_is_resegmented_into_its_columns(self):
        columns = [Column(tokens={"a": tok("كانوا")}), Column(tokens={"a": tok("يعملون")})]
        out = merge(columns, "b", [tok("كانوايعملون")])
        self.assertEqual(len(out), 2)
        # Both columns keep riwāyah b, so no word is reported missing.
        self.assertTrue(all("b" in c.tokens for c in out))
        self.assertEqual([c.boundary["b"] for c in out],
                         ["joined_in_source"] * 2)

    def test_an_inserted_word_gets_its_own_column(self):
        columns = [Column(tokens={"a": tok("تجري")}), Column(tokens={"a": tok("تحتها")})]
        out = merge(columns, "b", [tok("تجري"), tok("من"), tok("تحتها")])
        self.assertEqual([c.rasm for c in out], ["تجري", "من", "تحتها"])
        self.assertNotIn("a", out[1].tokens)      # only Bazzī has مِن at 9:101

    def test_distribute_groups_by_letters_not_by_position(self):
        cols = [Column(tokens={"a": tok("ما")}), Column(tokens={"a": tok("لي")})]
        groups = _distribute(cols, [tok("مالي")])
        self.assertEqual(len(groups), 1)
        self.assertEqual((len(groups[0][0]), len(groups[0][1])), (2, 1))

    def test_a_different_word_pairs_by_letters_not_by_position(self):
        # 40:26 — Ḥafṣ أَوۡ أَن against Warsh وَأَنْ.  Left-to-right pairing put
        # وَأَنْ against أَوۡ; the letters say it is أَن, and أَوۡ is the word
        # Warsh does not read.
        cols = [Column(tokens={"hafs": tok("او")}), Column(tokens={"hafs": tok("اں")})]
        out: list[Column] = []
        _pair_by_letters(cols, [tok("واں")], "warsh", out)
        self.assertEqual([sorted(c.tokens) for c in out], [["hafs"], ["hafs", "warsh"]])

    def test_a_declared_join_covers_both_columns(self):
        # 73:20 — the columns hold أَن لَّن; Dūrī prints أَلَّن.  Nothing is
        # missing: the one token covers two numbers.
        an, lan = real("أَن"), real("لَّن")
        an.surah = lan.surah = 73
        columns = [Column(tokens={"hafs": an}), Column(tokens={"hafs": lan})]
        joined = real("أَلَّن")
        joined.surah = 73
        out = merge(columns, "duri", [joined])
        self.assertEqual(len(out), 2)
        self.assertTrue(all(c.present("duri") for c in out))
        self.assertEqual([c.boundary["duri"] for c in out], [WRITTEN_JOINED] * 2)
        self.assertIs(out[1].covers["duri"], joined)
        self.assertNotIn("duri", out[1].tokens)

    def test_a_declared_join_already_aligned_is_split_for_the_others(self):
        # 72:16 — Ḥafṣ came first with وَأَلَّوِ; Warsh brings وَأَن لَّوِ.
        joined = real("وَأَلَّوِ")
        joined.surah = 72
        wa_an, law = real("وَأَن"), real("لَّوِ")
        wa_an.surah = law.surah = 72
        out = merge([Column(tokens={"hafs": joined})], "warsh", [wa_an, law])
        self.assertEqual(len(out), 2)
        self.assertEqual([c.rasm for c in out], [wa_an.rasm, law.rasm])
        self.assertEqual(out[0].boundary, {"hafs": WRITTEN_JOINED})
        self.assertIs(out[1].covers["hafs"], joined)
        self.assertNotIn("warsh", out[0].boundary)     # Warsh writes them apart


class TestClassify(unittest.TestCase):
    """A difference of hand and a difference of codex are not one label."""

    KEYS = ["hafs", "warsh"]

    def column(self, hafs: str, warsh: str) -> Column:
        return Column(tokens={"hafs": real(hafs), "warsh": real(warsh)})

    def test_plene_against_defective_is_its_own_status(self):
        # هَٰرُوتَ against هَارُوتَ is a difference of hand, not of codex: the two
        # typesettings disagree in both directions and every such word in the
        # corpus splits the seven the same single way.  It is reported, but
        # apart from the letters the codices actually disagree about.
        self.assertEqual(classify(self.column("هَٰرُوتَ", "هَارُوتَ"), self.KEYS),
                         STATUS_ALIF)
        self.assertEqual(classify(self.column("مُبَارَكࣰا", "مُبَٰرَكاࣰ"), self.KEYS),
                         STATUS_ALIF)
        self.assertEqual(rasm_plene("هَٰرُوتَ"), rasm_plene("هَارُوتَ"))
        # The bare rasm still keeps it: within one muṣḥaf it is that muṣḥaf's
        # own ḥadhf.
        self.assertNotEqual(rasm("هَٰرُوتَ"), rasm("هَارُوتَ"))

    def test_a_letter_one_codex_lacks_is_a_rasm_variant(self):
        self.assertEqual(classify(self.column("قُلۡ", "قَالَ"), self.KEYS),
                         STATUS_RASM)

    def test_a_letter_added_is_a_rasm_variant_not_an_alif_one(self):
        # 5:54 يَرۡتَدَّ / يَرۡتَدِدۡ and 43:71 تَشۡتَهِيهِ / تَشۡتَهِي: a letter on the line
        # that the other codex does not have at all.
        self.assertEqual(classify(self.column("يَرۡتَدَّ", "يَرۡتَدِدۡ"), self.KEYS),
                         STATUS_RASM)
        self.assertEqual(classify(self.column("تَشۡتَهِيهِ", "تَشۡتَهِي"), self.KEYS),
                         STATUS_RASM)

    def test_a_word_written_joined_is_not_a_rasm_variant(self):
        col = Column(tokens={"hafs": real("أَن"), "duri": real("أَلَّن")},
                     boundary={"duri": WRITTEN_JOINED})
        self.assertEqual(classify(col, ["hafs", "duri"]), "word_boundary")

    def test_a_dagger_against_nothing_is_not_a_rasm_variant(self):
        # 1:4 — ملك in every codex, read مالك by Ḥafṣ.  The qiraah survives in
        # `pointed`, so this is a dotting/vowelling difference, not a rasm one.
        self.assertNotEqual(classify(self.column("مَٰلِكِ", "مَلِكِ"), self.KEYS),
                            STATUS_RASM)
        self.assertNotEqual(classify(self.column("مَٰلِكِ", "مَلِكِ"), self.KEYS),
                            STATUS_IDENTICAL)


class TestAlifSplitsOneWay(unittest.TestCase):
    """The one fact `alif_variant` rests on, asserted rather than assumed."""

    def word(self, id_: int, **forms_: str) -> Word:
        return Word(id=id_, surah=1, index=id_, key=f"k{id_}", rasm="", pointed="",
                    rasm_uthmani="", plain="", status="alif_variant",
                    present=list(forms_), missing=[], forms=forms_, ayah={},
                    waqf={}, editorial={}, boundary={}, division=[], sajdah=[])

    def test_one_partition_passes(self):
        # Both directions are fine — what matters is who is on each side.
        words = [self.word(1, hafs="هَٰرُوتَ", bazzi="هَٰرُوتَ", warsh="هَارُوتَ"),
                 self.word(2, hafs="مُبَارَك", bazzi="مُبَارَك", warsh="مُبَٰرَك")]
        self.assertEqual(check_alif_splits(words), [])

    def test_makkah_leaving_the_kufi_side_is_reported(self):
        # Bazzī is Makkī.  A plene/defective word that puts it with Madinah is a
        # khilāf of the amṣār, not a house style, and the status would no longer
        # be warranted.
        words = [self.word(1, hafs="هَٰرُوتَ", bazzi="هَٰرُوتَ", warsh="هَارُوتَ"),
                 self.word(2, hafs="هَٰرُوتَ", bazzi="هَارُوتَ", warsh="هَارُوتَ")]
        problems = check_alif_splits(words)
        self.assertEqual([p["check"] for p in problems], ["alif_splits_one_way"])

    def test_other_statuses_are_not_its_business(self):
        words = [self.word(1, hafs="قُلۡ", warsh="قَالَ")]
        words[0].status = "rasm_variant"
        self.assertEqual(check_alif_splits(words), [])


class TestShapeOfDifference(unittest.TestCase):
    """What kind of letter difference a rasm variant is."""

    def word(self, **forms_: str) -> Word:
        return Word(id=1, surah=1, index=1, key="k",
                    rasm=rasm(next(iter(forms_.values()))), pointed="", rasm_uthmani="",
                    plain="", status=STATUS_RASM, present=list(forms_),
                    missing=[], forms=forms_, ayah={}, waqf={}, editorial={}, boundary={},
                    division=[], sajdah=[])

    def test_final_shapes_fold_to_their_class(self):
        # ں and ى are a nūn and a yāʾ at the end of a word; medially both are ٮ.
        self.assertEqual(unpositioned("ٮسٮهى"), "ٮسٮهٮ")
        self.assertEqual(unpositioned("ٮعملوں"), "ٮعملوٮ")
        self.assertEqual(unpositioned("ٮعملوٮ"), "ٮعملوٮ")

    def test_one_letter_more(self):
        # 5:54 يَرۡتَدَّ/يَرۡتَدِدۡ — a dāl added, nothing exchanged.
        self.assertTrue(_difference_is_length(
            self.word(hafs="يَرۡتَدَّ", warsh="يَرۡتَدِدۡ")))
        # 43:71 تَشۡتَهِيهِ/تَشۡتَهِي — a hāʾ added.  Only the final-shape fold makes
        # that visible: ٮسٮهى against ٮسٮهٮه would otherwise read as a swap too.
        self.assertTrue(_difference_is_length(
            self.word(hafs="تَشۡتَهِيهِ", warsh="تَشۡتَهِي")))

    def test_one_letter_for_another(self):
        # 91:15 وَلَا/فَلَا and 7:137 كَلِمَتُ/كَلِمَةُ — exchanged, not added.
        self.assertFalse(_difference_is_length(
            self.word(hafs="وَلَا", warsh="فَلَا")))
        self.assertFalse(_difference_is_length(
            self.word(hafs="كَلِمَتُ", warsh="كَلِمَةُ")))


class TestStarts(unittest.TestCase):
    """Every layer is a sorted list of positions, one per unit."""

    def test_a_start_is_where_the_value_changes(self):
        self.assertEqual(_starts([1, 1, 1, 2, 2]), [0, 3])

    def test_a_single_word_unit_is_one_start(self):
        self.assertEqual(_starts([7]), [0])

    def test_a_repeated_value_that_is_not_adjacent_starts_again(self):
        # Āyah numbers restart every sūrah, so 1 follows 1 across a boundary
        # without the two being the same āyah.
        self.assertEqual(_starts([(1, 1), (1, 2), (2, 1)]), [0, 1, 2])


class TestMarks(unittest.TestCase):
    """A mark says which side of the word it is printed on."""

    def word(self, **kw):
        return Word(id=1, surah=1, index=1, key="k", rasm="r", pointed="p",
                    rasm_uthmani="u", plain="s", status=STATUS_IDENTICAL,
                    present=["hafs"], missing=[], forms={"hafs": "u"},
                    ayah={"hafs": 1}, waqf=kw.get("waqf", {}),
                    editorial=kw.get("editorial", {}), boundary={},
                    division=kw.get("division", []), sajdah=kw.get("sajdah", []),
                    sajdah_line=kw.get("sajdah_line", []),
                    place={})

    def test_rubu_al_hizb_sits_before_the_word(self):
        self.assertEqual(_marks(self.word(division=["hafs"]), "hafs"),
                         [{"kind": "division", "side": "before", "sign": "۞"}])

    def test_a_waqf_mark_sits_after_it(self):
        self.assertEqual(_marks(self.word(waqf={"hafs": "ۖ"}), "hafs"),
                         [{"kind": "waqf", "side": "after", "sign": "ۖ"}])

    def test_the_sajdah_line_is_emitted_inside_the_sajdah_mark(self):
        # Re-attaching a word's `after` marks in the order emitted has to
        # reproduce ``يَسۡجُدُونَۤ۩`` as the release prints it.
        marks = _marks(self.word(waqf={"hafs": "۩"}, sajdah=["hafs"],
                                 sajdah_line=["hafs"]), "hafs")
        self.assertEqual([m["kind"] for m in marks], ["sajdah_line", "sajdah"])
        self.assertEqual("".join(m["sign"] for m in marks), "ۤ۩")

    def test_the_sah_is_published_not_deleted(self):
        # U+08CC is printed 9,950 times in the v3.0 Warsh document.  It is not
        # a letter, so it is peeled like a waqf mark — and not dropped, because
        # the release prints it.
        self.assertEqual(_marks(self.word(editorial={"hafs": "࣌"}), "hafs"),
                         [{"kind": "sah", "side": "after", "sign": "࣌"}])

    def test_sajdah_is_its_own_kind_not_a_waqf_mark(self):
        # ۩ arrives through the same channel as the waqf marks and must not
        # also be reported as one.
        marks = _marks(self.word(waqf={"hafs": "۩"}, sajdah=["hafs"]), "hafs")
        self.assertEqual(marks, [{"kind": "sajdah", "side": "after", "sign": "۩"}])

    def test_a_word_of_another_riwayah_carries_none_of_them(self):
        self.assertEqual(_marks(self.word(division=["hafs"]), "warsh"), [])

    def test_the_marks_keep_the_order_the_release_wrote(self):
        # Warsh writes the ṣaḥḥa before ۩ at all 13 sajdah words; collected by
        # kind, ۩ came out first and re-attached as a token never printed.
        word = self.word(waqf={"hafs": "۩"}, sajdah=["hafs"],
                         editorial={"hafs": "࣌"}, division=["hafs"])
        word.trailing = {"hafs": "࣌۩"}
        marks = _marks(word, "hafs")
        self.assertEqual([m["kind"] for m in marks], ["division", "sah", "sajdah"])

    def test_a_sign_written_twice_keeps_both_places(self):
        word = self.word(waqf={"hafs": "ۖ۩"}, sajdah=["hafs"],
                         editorial={"hafs": "࣌࣌"})
        word.trailing = {"hafs": "࣌ۖ࣌۩"}
        signs = "".join(m["sign"] for m in _marks(word, "hafs"))
        self.assertEqual(signs, "࣌ۖ࣌۩")


class TestNumbering(unittest.TestCase):
    """The numbering block is the whole map from positions to numbers."""

    def word(self, n, **kw):
        return Word(id=n, surah=1, index=n, key="k", rasm="r", pointed="p",
                    rasm_uthmani="u", plain="s", status=STATUS_IDENTICAL,
                    present=list(kw.get("forms", {"a": "u"})), missing=[],
                    forms=kw.get("forms", {"a": "u"}), ayah={"a": 1}, waqf={}, editorial={},
                    boundary={}, division=[], sajdah=[], place={},
                    continuation=kw.get("continuation", []))

    def test_a_missing_number_is_a_gap_not_a_position(self):
        words = [self.word(1), self.word(2, forms={"b": "u"}), self.word(3)]
        printed, missing = printed_words(words, "a")
        self.assertEqual([p.position for p in printed], [0, 1])
        self.assertEqual(numbering(printed, missing, total=3),
                         {"total": 3, "missing": [2], "written_joined": []})

    def test_a_joined_word_covers_a_run(self):
        words = [self.word(1), self.word(2), self.word(3, continuation=["a"]),
                 self.word(4)]
        printed, missing = printed_words(words, "a")
        self.assertEqual(len(printed), 3)
        self.assertEqual(numbering(printed, missing, total=4)["written_joined"],
                         [{"position": 1, "numbers": [2, 3]}])

    def test_the_invariants_catch_a_run_that_does_not_tile(self):
        doc = {"mushaf": {"key": "x", "word_count": 2}, "words": ["a", "b"],
               "numbering": {"total": 3, "missing": [], "written_joined": []}}
        self.assertTrue(any(p["check"] == "numbering_tiles"
                            for p in check_numbering({"x": doc})))


class TestPublishedFiles(unittest.TestCase):
    """The committed data/ must satisfy what the spec promises.

    Skipped when data/ has not been built; run after ``python3 pipeline/build.py``.
    """

    KEYS = ["hafs", "shubah", "warsh", "qalun", "duri", "susi", "bazzi"]

    @classmethod
    def setUpClass(cls):
        paths = [ROOT / "data" / "mushaf" / f"{k}.json" for k in cls.KEYS]
        if not all(p.exists() for p in paths):
            raise unittest.SkipTest("data/ not built")
        cls.docs = {k: json.loads(p.read_text(encoding="utf-8"))
                    for k, p in zip(cls.KEYS, paths)}

    def test_numbering_tiles_the_master(self):
        self.assertEqual(check_numbering(self.docs), [])
        self.assertEqual({d["numbering"]["total"] for d in self.docs.values()},
                         {77434})

    def test_positions_are_well_formed(self):
        self.assertEqual(check_positions(self.docs), [])

    def test_written_joined_is_exactly_the_two_ayahs(self):
        # Ḥafṣ, Shuʿbah, Bazzī at 72:16; Dūrī, Sūsī at 73:20.  The issue's
        # claim that these five āyāt are the entire scope, asserted.
        seen = {(k, tuple(j["numbers"]))
                for k, d in self.docs.items()
                for j in d["numbering"]["written_joined"]}
        self.assertEqual(seen, {
            ("hafs", (73950, 73951)), ("shubah", (73950, 73951)),
            ("bazzi", (73950, 73951)),
            ("duri", (74226, 74227)), ("susi", (74226, 74227))})

    def test_missing_is_exactly_the_three_words(self):
        missing = {k: d["numbering"]["missing"] for k, d in self.docs.items()}
        self.assertEqual(missing["hafs"], [25685])           # Bazzī's مِن
        self.assertEqual(missing["warsh"], [25685, 60522, 69720])  # + أَوۡ, هُوَ
        self.assertEqual(missing["bazzi"], [60522])

    def test_ayah_slices_are_correct_in_all_seven(self):
        for k, d in self.docs.items():
            a = d["ayah_starts"]
            first = d["words"][a[0]:a[1]]
            if d["counting"]["basmalah_counted"]:
                self.assertEqual(len(first), 4, k)            # the basmalah
                self.assertEqual(a[0], 0, k)
            else:
                self.assertEqual(a[0], 4, k)                  # after the basmalah
                self.assertEqual(len(first), 4, k)            # ٱلۡحَمۡدُ لِلَّهِ رَبِّ ٱلۡعَٰلَمِينَ
            self.assertEqual(len(a), d["counting"]["ayah_count"], k)
            # Slicing never crosses a sūrah: the last āyah of sūrah 1 ends
            # where sūrah 2 starts.
            self.assertEqual(a[d["surahs"][1]["first_ayah"]], d["surah_starts"][1], k)

    def test_every_file_says_what_words_is_not(self):
        # The mark layer is not inside words[i], and a consumer reading words
        # has no way to know that from the array itself.  Every file says so
        # beside its layer list, with the two conventions that put the signs
        # back (quran-ws/quran-text#21).
        for k, d in self.docs.items():
            text = d["layers"]["text"]
            self.assertEqual(text["words_exclude"], ["marks"], k)
            self.assertIn("marks", text["how"], k)
            for convention in ('"after"', '"before"'):
                self.assertIn(convention, text["reattach"], k)

    def test_reattaching_the_marks_gives_the_printed_ayah(self):
        # The conventions the file states, applied: `after` with no space,
        # `before` with one.  Ḥafṣ 2:1-2 carries a waqf mark; 2:142 carries ۞.
        d = self.docs["hafs"]
        at = {}
        for position, kind in d["marks"]:
            at.setdefault(position, []).append(d["mark_types"][kind])
        def token(i):
            marks = at.get(i, [])
            return ("".join(m["sign"] + " " for m in marks if m["side"] == "before")
                    + d["words"][i]
                    + "".join(m["sign"] for m in marks if m["side"] == "after"))
        signed = [i for i in range(200) if at.get(i)]
        self.assertTrue(signed)
        first = signed[0]
        self.assertNotEqual(token(first), d["words"][first])
        divisions = [i for i, marks in at.items()
                     if any(m["side"] == "before" for m in marks)]
        self.assertEqual(len(divisions), 199)
        self.assertTrue(token(divisions[0]).startswith("۞ "))

    def test_an_unborne_hamzah_keeps_its_seat(self):
        # 9:120 ``يَطَـُٔونَ``: without the kashida the fatḥah and the ḍammah
        # stand in one run and nothing says which is the ṭāʾ's.
        d = self.docs["hafs"]
        word = d["words"][26107]
        self.assertIn("\u0640", word)
        before, after = word.split("\u0640")
        self.assertIn("\u064e", before)
        self.assertIn("\u0654", after)
        self.assertIn("\u064f", after)

    def test_counting_systems_are_as_expected(self):
        systems = {k: d["counting"]["system"] for k, d in self.docs.items()}
        self.assertEqual(systems, {
            "hafs": "kufi", "shubah": "kufi",
            "warsh": "madani-last", "qalun": "madani-last",
            "duri": "madani-first", "susi": "madani-first",
            "bazzi": "makki"})
        counts = {k: d["counting"]["ayah_count"] for k, d in self.docs.items()}
        self.assertEqual(counts, {"hafs": 6236, "shubah": 6236, "warsh": 6214,
                                  "qalun": 6214, "duri": 6217, "susi": 6218,
                                  "bazzi": 6220})

    def test_printed_and_attributed_counts_are_separate_fields(self):
        # The attribution is a fact about the qāriʾ; the printed count is a
        # measurement of one printing.  Abū ʿAmr is Baṣrī and both of his
        # printed muṣḥafs carry First Madani, so one field could never hold
        # both.  ``system_printed`` restates ``system`` under the name that
        # says which of the two questions it answers, matching the words
        # qiraat-ayah-map publishes on its side.
        for key, d in self.docs.items():
            c = d["counting"]
            self.assertEqual(c["system_printed"], c["system"], key)
            self.assertEqual(c["differs_from_association"],
                             c["system_printed"] != c["system_associated_with_qari"], key)
        printed = {k: d["counting"]["system_printed"] for k, d in self.docs.items()}
        attributed = {k: d["counting"]["system_associated_with_qari"]
                      for k, d in self.docs.items()}
        self.assertEqual(printed["duri"], "madani-first")
        self.assertEqual(printed["susi"], "madani-first")
        self.assertEqual(attributed["duri"], "basri")
        self.assertEqual(attributed["susi"], "basri")
        self.assertEqual({k for k, d in self.docs.items()
                          if d["counting"]["differs_from_association"]},
                         {"duri", "susi"})

    def test_a_printed_count_names_the_release_it_was_measured_from(self):
        # Printings of one muṣḥaf disagree with each other, so a printed count
        # is only ever a statement about the package named here.  Dūrī is on a
        # 2022 package while the other six are on 2026 v3.0 releases; a later
        # KFGQPC release of it has to be measured again, not assumed.
        years = {k: d["counting"]["measured_from"]["release_year"]
                 for k, d in self.docs.items()}
        self.assertEqual(years["duri"], 2022)
        self.assertEqual({k for k, y in years.items() if y != 2026}, {"duri"})
        self.assertEqual(self.docs["duri"]["counting"]["measured_from"]["package"],
                         "UthmanicDouri_V20.zip")
        for key, d in self.docs.items():
            self.assertEqual(d["counting"]["measured_from"]["package"],
                             d["provenance"]["text"]["package"], key)

    def test_the_attribution_is_read_under_either_upstream_name(self):
        # Upstream is renaming ``counting_system`` to
        # ``counting_system_associated_with_qari`` for the same reason this
        # split exists.  Re-vendoring across that rename must not change what
        # is published here, and a record carrying neither name must fail
        # loudly rather than lose an attribution.
        self.assertEqual(attributed_system_id("abu-amr", {"counting_system": "basri"}), "basri")
        self.assertEqual(
            attributed_system_id("abu-amr", {"counting_system_associated_with_qari": "basri"}),
            "basri")
        self.assertEqual(
            attributed_system_id("abu-amr", {"counting_system": "basri",
                                             "counting_system_associated_with_qari": "basri"}),
            "basri")
        with self.assertRaises(ValueError):
            attributed_system_id("abu-amr", {"name_en": "Abu Amr"})

    def test_duri_and_susi_part_company_at_67_9_only(self):
        d, s = self.docs["duri"]["counting"], self.docs["susi"]["counting"]
        differ = [(a["kufi"], a["counted"], b["counted"])
                  for a, b in zip(d["khilaf"], s["khilaf"])
                  if a["counted"] != b["counted"]]
        self.assertEqual(differ, [("67:9", False, True)])
        self.assertEqual(next(a for a in d["khilaf"] if a["kufi"] == "67:9")["follows"],
                         ["abu-jafar"])
        self.assertEqual(next(a for a in s["khilaf"] if a["kufi"] == "67:9")["follows"],
                         ["shayba"])

    def test_unexplained_is_allowlisted(self):
        from qurantext.counting import check_unexplained, open_findings
        self.assertEqual(check_unexplained(self.docs), [])
        unexplained = {(k, u["surah"], u["ayah"]) for k, d in self.docs.items()
                       for u in d["counting"]["unexplained"]}
        self.assertEqual(unexplained,
                         {(f["mushaf"], f["surah"], f["ayah"]) for f in open_findings()})

    def test_the_word_index_gives_every_number_a_text(self):
        path = ROOT / "data" / "word-index.json"
        if not path.exists():
            self.skipTest("word index not built")
        index = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual([w["number"] for w in index["words"]], list(range(1, 77435)))
        law = index["words"][73950]
        # The text is the release's own codepoints, which order a shaddah and
        # its vowel the other way round from NFC: compare the way the file
        # tells a consumer to compare.
        import unicodedata
        nfc = lambda t: unicodedata.normalize("NFC", t)
        self.assertEqual(nfc(law["rasm_uthmani"]), nfc("لَّوِ"))  # not Ḥafṣ's joined form
        self.assertEqual(nfc(law["forms"]["hafs"]), nfc("وَأَلَّوِ"))
        self.assertEqual(law["hafs"], index["words"][73949]["hafs"])
        self.assertIsNone(index["words"][25684]["hafs"])   # Ḥafṣ lacks مِن
        self.assertEqual(index["words"][25684]["missing"],
                         ["hafs", "shubah", "warsh", "qalun", "duri", "susi"])

    def test_the_ayah_map_answers_what_an_ayah_is_elsewhere(self):
        path = ROOT / "data" / "ayah-map.json"
        if not path.exists():
            self.skipTest("ayah map not built")
        rows = json.loads(path.read_text(encoding="utf-8"))["ayahs"]
        self.assertEqual(len(rows), 6236)
        at = {(r["surah"], r["ayah"]): r for r in rows}
        # The basmalah is 1:1 in Ḥafṣ and unnumbered in Warsh.
        self.assertEqual(at[(1, 1)]["warsh"],
                         {"surah": 1, "ayah": 0, "relation": "unnumbered"})
        # 67:9 is one āyah in Ḥafṣ and two in Sūsī.
        self.assertEqual(at[(67, 9)]["susi"]["relation"], "split")
        self.assertEqual(at[(67, 9)]["duri"]["relation"], "same")
        # Everything Ḥafṣ maps onto itself unchanged.
        self.assertTrue(all(r["hafs"] == {"surah": r["surah"], "ayah": r["ayah"],
                                          "relation": "same"} for r in rows))


class TestRasmImlaiPairing(unittest.TestCase):
    """Bringing an āyah-level column down to the word."""

    def test_equal_counts_pair_across(self):
        self.assertEqual(_pair(["ا", "ب"], ["a", "b"]), ["a", "b"])

    def test_one_rasm_uthmani_word_written_as_two_rasm_imlai_ones_is_joined(self):
        # أَوَلَا is one word on the line and two in plain spelling.
        got = _pair(["أَوَلَا", "يَعۡلَمُونَ"], ["أو", "لا", "يعلمون"])
        self.assertEqual(got, ["أو لا", "يعلمون"])

    def test_fewer_rasm_imlai_tokens_is_refused_rather_than_guessed(self):
        self.assertIsNone(_pair(["ا", "ب", "ج"], ["a", "b"]))


class TestTokenPlacement(unittest.TestCase):
    """A word has to keep its place on the page through the mark-peeling."""

    def test_a_word_takes_the_place_of_its_own_token(self):
        toks = tokenize_ayah(1, 1, "بِسۡمِ ٱللَّهِ",
                             [Place(1, 2), Place(1, 3)])
        self.assertEqual([(t.page, t.line) for t in toks], [(1, 2), (1, 3)])

    def test_a_standalone_symbol_does_not_consume_a_place(self):
        # ۞ stands between words and produces no token, so the word after it
        # must still take the position that belongs to it.
        toks = tokenize_ayah(2, 26, "۞ إِنَّ ٱللَّهَ",
                             [Place(5, 1), Place(5, 1), Place(5, 2)])
        self.assertEqual(len(toks), 2)
        self.assertTrue(toks[0].division)
        self.assertEqual([(t.page, t.line) for t in toks], [(5, 1), (5, 2)])

    def test_no_places_means_no_placement_rather_than_a_wrong_one(self):
        toks = tokenize_ayah(1, 1, "بِسۡمِ ٱللَّهِ")
        self.assertEqual([(t.page, t.line) for t in toks], [(0, 0), (0, 0)])


class TestGeneratedDate(unittest.TestCase):
    """The ``generated`` stamp must not come from the clock.

    Nine sites write it and ``manifest.json`` hashes everything under them, so a
    date that moved with the calendar churned every checksum in the dataset on a
    build that had changed nothing.  See :mod:`qurantext.stamp`.
    """

    def setUp(self):
        self.saved = os.environ.pop("SOURCE_DATE_EPOCH", None)

    def tearDown(self):
        os.environ.pop("SOURCE_DATE_EPOCH", None)
        if self.saved is not None:
            os.environ["SOURCE_DATE_EPOCH"] = self.saved

    def test_default_is_the_declared_edition(self):
        self.assertEqual(stamp.generated(), stamp.EDITION)

    def test_edition_is_a_schema_date(self):
        # Every schema declares `generated` as {"type": "string", "format": "date"}.
        self.assertRegex(stamp.EDITION, r"^\d{4}-\d{2}-\d{2}$")

    def test_source_date_epoch_is_honoured_in_utc(self):
        os.environ["SOURCE_DATE_EPOCH"] = "1757289600"
        self.assertEqual(stamp.generated(), "2025-09-08")
        os.environ["SOURCE_DATE_EPOCH"] = "0"
        self.assertEqual(stamp.generated(), "1970-01-01")

    def test_nonsense_epoch_stops_the_build(self):
        os.environ["SOURCE_DATE_EPOCH"] = "yesterday"
        with self.assertRaises(SystemExit):
            stamp.generated()

    def test_published_files_carry_the_same_date(self):
        manifest = ROOT / "data" / "manifest.json"
        if not manifest.exists():
            raise unittest.SkipTest("data/ not built")
        doc = json.loads(manifest.read_text(encoding="utf-8"))
        self.assertEqual(doc["generated"], stamp.EDITION)


class TestPrintedText(unittest.TestCase):
    """A file, its marks re-attached, has to spell its release exactly."""

    # Escaped, because these are the release's codepoints in the release's
    # order, and an editor or a paste can silently normalise literal Arabic.
    YAUDUHU = "\u064a\u064e\u0640\u0654\u064f\u0648\u062f\u064f\u0647\u064f\u06e5"
    BIMA = "\u0628\u0650\u0645\u064e\u0627\u0653"         # alif + maddah, not U+0622
    YASJUDUN = "\u064a\u064e\u0633\u0652\u062c\u064f\u062f\u064f\u0648\u0646\u064e"
    RELEASE = f"\u06de {YAUDUHU} {BIMA} {YASJUDUN}\u08cc\u06e9"  # ۞ … ṣaḥḥa, then ۩
    MARK_TYPES = [{"kind": "sah", "side": "after", "sign": "\u08cc"},
                  {"kind": "sajdah", "side": "after", "sign": "\u06e9"},
                  {"kind": "division", "side": "before", "sign": "\u06de"}]

    def doc(self, words, marks=((0, 2), (2, 0), (2, 1))):
        return {"words": list(words), "marks": [list(m) for m in marks],
                "mark_types": self.MARK_TYPES}

    def check(self, doc):
        class R:
            key = "hafs"
        return check_printed_text({"hafs": doc}, [R()],
                                  release=lambda r: "".join(self.RELEASE.split()))

    def test_the_release_as_published_passes(self):
        doc = self.doc([self.YAUDUHU, self.BIMA, self.YASJUDUN])
        self.assertEqual(printed_text(doc), "".join(self.RELEASE.split()))
        self.assertEqual(self.check(doc), [])

    def test_nfc_is_caught(self):
        # NFC keeps every kind of codepoint somewhere, so a check by kind passes.
        import unicodedata
        words = [unicodedata.normalize("NFC", w)
                 for w in (self.YAUDUHU, self.BIMA, self.YASJUDUN)]
        self.assertNotEqual(words[1], self.BIMA)
        self.assertEqual(len(self.check(self.doc(words))), 1)

    def test_a_kashida_dropped_from_one_word_is_caught(self):
        seatless = self.YAUDUHU.replace("\u0640", "")
        self.assertEqual(len(self.check(self.doc([seatless, self.BIMA, self.YASJUDUN]))), 1)

    def test_marks_in_the_wrong_order_are_caught(self):
        doc = self.doc([self.YAUDUHU, self.BIMA, self.YASJUDUN],
                       marks=((0, 2), (2, 1), (2, 0)))
        self.assertEqual(len(self.check(doc)), 1)

    def test_a_before_mark_on_the_wrong_word_is_caught(self):
        doc = self.doc([self.YAUDUHU, self.BIMA, self.YASJUDUN],
                       marks=((1, 2), (2, 0), (2, 1)))
        self.assertEqual(len(self.check(doc)), 1)

    def test_the_reference_is_read_past_the_loader(self):
        # The loader is where the kashida used to be deleted.  A reference taken
        # from its output would agree with the deletion; this one must not.
        from unittest import mock
        from qurantext import sources
        class R:
            key = "hafs"
            spec = next(s for s in sources.REGISTRY if s.key == "hafs")
        lossy = lambda text: text.replace("\u0640", "")
        with mock.patch.object(sources, "strip_controls", lossy):
            text = release_text(R())
        # 536 in the document; one is in the heading of al-Māʾidah, not the text.
        self.assertEqual(text.count("\u0640"), 535)


if __name__ == "__main__":
    unittest.main()
