"""Supplier names with words added after the legal form ("SOFTCAT LTD - FCA"): python -m unittest test_names"""
import unittest

import fetch_and_score as F
import icp_profile as I


def row(name, coh=None):
    c = F.company_part(name)
    return dict(supplier=name, coh=coh, nname=F.norm_name(c), extra=c != name)


def accounts(*rows):
    return {k: sorted(x["supplier"] for x in xs) for k, xs in F.merge([row(*r) for r in rows]).items()}


class Names(unittest.TestCase):
    def test_words_after_the_legal_form_are_dropped(self):
        for name, want in [("SOFTCAT LTD - FCA", "softcat"), ("WSP UK Ltd MAIN", "wspuk"), ("Softcat Plc of Solar House", "softcat"),
                           ("Jeremy Benn Associates Limited (t/a JBA Consulting)", "jeremybennassociates"), ("Opus Ltd. trading as Opus Telecoms", "opus"),
                           ("VIRGIN MEDIA BUSINESS LIMITED-WHT", "virginmediabusiness"), ("TLT LLP (CD Added for CCS Contracts)", "tlt"),
                           ("ICS Operations T/A Xyla Elective Care Limited", "icsoperations"), ("ICS Operations Limited Ltd Trading as Xyla", "icsoperations"),
                           ("Critiqom Limited t/a Mail Metrics Limited", "critiqom")]:
            self.assertEqual(F.norm_name(F.company_part(name)), want, name)

    def test_plain_names_stay_whole(self):
        for name in ["Softcat Plc", "Softcat plc.", "Phoenix Software", "Limited Edition Cars", "Limitless Care", "TA Services", "T/A Cars", "Société Générale", "株式会社", "", "Ltd"]:
            self.assertEqual(F.company_part(name), name, name)

    def test_two_firms_in_one_name_stay_whole(self):
        for name in ["Ensono Ltd and Ensono Digital Ltd", "OCS Limited / FES Support Services Limited", "Muse Places Limited / Morgan Sindall Consortium",
                     "Insight Executive Group Limited in partnership with Archer Mac L", "Alpha Ltd & Beta", "Alpha Ltd joint venture", "Alpha Ltd JV",
                     "Priory Group Limited (As Entity Priory Rehabilitation Services Ltd)"]:
            self.assertEqual(F.company_part(name), name, name)

    def test_one_account_whatever_the_order(self):
        rows = [("SOFTCAT LTD - FCA",), ("Softcat Plc", "02174990"), ("Softcat Limited",), ("Softcat Plc of Solar House", "02174990")]
        for rs in (rows, rows[::-1]):
            self.assertEqual(list(accounts(*rs)), ["coh:02174990"])

    def test_own_other_number_stays_apart(self):
        got = accounts(("Vinci Construction UK Limited", "02295904"), ("Vinci Construction UK Limited trading as Vinci Facilities", "15700897"))
        self.assertEqual(len(got), 2)

    def test_number_next_to_a_longer_name_never_wins(self):
        rows = [row("Priory Group Limited (NTN)", "04433253"), row("Priory Group Limited", "04433255"), row("Priory Group Ltd")]
        F.link_numbers(rows)
        self.assertEqual(rows[2]["coh"], "04433255")

    def test_same_plain_name_two_numbers_still_one_account(self):
        self.assertEqual(len(accounts(("Phoenix Software Ltd", "02548628"), ("Phoenix Software", "09999999"))), 1)

    def test_filler_number_is_not_a_number(self):
        for n in ("00000000", "0"): self.assertIsNone(F.coh_number("GB-COH-" + n, None))
        self.assertEqual(F.coh_number("GB-COH-2174990", None), "02174990")

    def test_one_wrong_number_does_not_glue_two_firms(self):
        rows = [("Softcat Plc", "02465350"), ("CDW Limited", "02465350"), ("CDW Ltd", "02465350"), ("Softcat Plc", "02174990"), ("Softcat Plc", "02174990"), ("Softcat Ltd",)]
        for rs in (rows, rows[::-1]):
            got = accounts(*rs)
            self.assertEqual(sorted(got), ["coh:02174990", "coh:02465350"])
            self.assertEqual(len(got["coh:02174990"]), 4)  # the slip goes back to its own company

    def test_new_name_of_a_company_keeps_its_number(self):
        got = accounts(("Faithful Gould Ltd", "02236832"), ("Atkins PPS Ltd", "02236832"), ("Atkins PPS Ltd", "02236832"), ("Faithful Gould Ltd",))
        self.assertEqual(list(got), ["coh:02236832"])

    def test_shown_name_is_the_usual_spelling(self):
        def shown(*names): return F.shown_name([dict(supplier=n, notice=i) for i, n in enumerate(names)])
        self.assertEqual(shown("Softcat PLC", "Softcat Plc", "Softcat Plc", "SOFTCAT PLC", "Softcat Limited", "Softcat Limited"), "Softcat Plc")
        self.assertEqual(shown("CIVICA UK LIMITED", "CIVICA UK LIMITED", "Civica UK Limited", "Civica UK Ltd"), "Civica UK Limited")  # capitals only if nothing else
        self.assertEqual(shown("XMA LTD"), "XMA LTD")
        self.assertEqual(shown(*["CDW LIMITED"] * 50, "Cdw Limited"), "CDW LIMITED")  # one odd spelling does not win
        self.assertEqual(shown("Softcat Plc ", "Softcat  Plc", "Softcat Plc"), "Softcat Plc")
        self.assertEqual(shown("B Ltd", "A Ltd"), shown("A Ltd", "B Ltd"))
        lots = [dict(supplier="Acme Ltd", notice=1)] * 5 + [dict(supplier="Acme Limited", notice=n) for n in (2, 3)]
        self.assertEqual(F.shown_name(lots), "Acme Limited")  # one notice with many lots speaks once

    def test_unknown_company_groups_with_itself_only(self):
        got = accounts(("Portmaster Limited T/A Capital Cars",), ("Portmaster Ltd",), ("Capital Cars",))
        self.assertEqual(sorted(map(len, got.values())), [1, 2])

    def test_lookalike_groups_use_the_same_accounts(self):
        g = I.supplier_groups([row("SOFTCAT LTD - FCA"), row("Softcat Plc", "02174990")])
        self.assertEqual(list(g), ["c:02174990"])


if __name__ == "__main__":
    unittest.main()
